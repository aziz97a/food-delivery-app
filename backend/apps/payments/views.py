import logging
import json
import hmac
import hashlib
import stripe
from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated, AllowAny

from common.utils import success_response, error_response
from common.permissions import IsCustomer, IsAdmin
from apps.orders.models import Order
from .serializers import PaymentInitiateSerializer, PaymentSerializer
from .models import Payment
from .services import (
    initiate_payment,
    process_successful_payment,
    process_failed_payment,
    refund_payment
)

logger = logging.getLogger(__name__)


class PaymentInitiateView(APIView):
    """View to initiate a payment intent/token for an order."""
    permission_classes = [IsAuthenticated, IsCustomer]

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request):
        serializer = PaymentInitiateSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message="Invalid payment request data.",
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST
            )

        order = serializer.validated_data['order']
        provider = serializer.validated_data['provider']
        callback_url = settings.IYZICO_CALLBACK_URL

        try:
            payment_details = initiate_payment(order, provider, callback_url)
            return success_response(payment_details, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            return error_response(
                code='PAYMENT_INITIATION_FAILED',
                message=str(e),
                details=e.message_dict if hasattr(e, 'message_dict') else {},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            logger.exception("Failed to initiate payment")
            return error_response(
                code='INTERNAL_ERROR',
                message="An internal error occurred during payment initiation.",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class PaymentStatusView(APIView):
    """View to check the payment status of an order."""
    permission_classes = [IsAuthenticated]

    def get(self, request, order_id):
        try:
            order = Order.objects.select_related('payment').get(id=order_id)
        except Order.DoesNotExist:
            return error_response(
                code='ORDER_NOT_FOUND',
                message="Order not found.",
                status=status.HTTP_404_NOT_FOUND
            )

        # Enforce permissions: Must be customer who owns it, or staff
        if order.customer != request.user and not request.user.is_staff:
            return error_response(
                code='PERMISSION_DENIED',
                message="You do not have permission to view this order's payment status.",
                status=status.HTTP_403_FORBIDDEN
            )

        try:
            payment = order.payment
            serializer = PaymentSerializer(payment)
            return success_response(serializer.data)
        except Payment.DoesNotExist:
            return error_response(
                code='PAYMENT_NOT_FOUND',
                message="No payment record exists for this order.",
                status=status.HTTP_404_NOT_FOUND
            )


class AdminRefundView(APIView):
    """Admin-only view to issue a refund for an order's payment."""
    permission_classes = [IsAuthenticated, IsAdmin]

    @method_decorator(ratelimit(key='user', rate='10/m', method='POST', block=True))
    def post(self, request, order_id):
        try:
            order = Order.objects.get(id=order_id)
        except Order.DoesNotExist:
            return error_response(
                code='ORDER_NOT_FOUND',
                message="Order not found.",
                status=status.HTTP_404_NOT_FOUND
            )

        try:
            payment = refund_payment(order, request.user)
            serializer = PaymentSerializer(payment)
            return success_response(serializer.data)
        except ValidationError as e:
            return error_response(
                code='REFUND_FAILED',
                message=str(e),
                details=e.message_dict if hasattr(e, 'message_dict') else {},
                status=status.HTTP_400_BAD_REQUEST
            )
        except Exception as e:
            logger.exception("Failed to refund payment")
            return error_response(
                code='INTERNAL_ERROR',
                message="An internal error occurred during refund processing.",
                status=status.HTTP_500_INTERNAL_SERVER_ERROR
            )


class StripeWebhookView(APIView):
    """Unauthenticated callback endpoint for Stripe webhook events."""
    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key='ip', rate='30/m', method='POST', block=True))
    def post(self, request):
        payload = request.body
        sig_header = request.headers.get('STRIPE_SIGNATURE')
        webhook_secret = getattr(settings, 'STRIPE_WEBHOOK_SECRET', '')

        if not webhook_secret or webhook_secret == 'whsec_placeholder':
            logger.critical("Stripe webhook secret is not configured.")
            return error_response(
                'WEBHOOK_NOT_CONFIGURED',
                'Stripe webhook verification is not configured.',
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not sig_header:
            return error_response(
                'INVALID_SIGNATURE',
                'Stripe signature header is required.',
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            event = stripe.Webhook.construct_event(payload, sig_header, webhook_secret)
        except ValueError:
            return error_response('INVALID_PAYLOAD', 'Invalid payload.', status=status.HTTP_400_BAD_REQUEST)
        except stripe.error.SignatureVerificationError:
            return error_response('INVALID_SIGNATURE', 'Signature verification failed.', status=status.HTTP_400_BAD_REQUEST)

        # Process the event
        event_type = event.get('type')
        event_data = event.get('data', {}).get('object', {})
        
        provider_ref = event_data.get('id')
        if not provider_ref:
            return error_response('INVALID_EVENT_DATA', 'Missing event object identifier.', status=status.HTTP_400_BAD_REQUEST)

        logger.info(f"Received Stripe webhook event: {event_type} for reference {provider_ref}")

        if event_type == "payment_intent.succeeded":
            try:
                process_successful_payment(provider_ref)
            except ValidationError as e:
                return error_response('PROCESS_FAILED', str(e), status=status.HTTP_400_BAD_REQUEST)
        elif event_type == "payment_intent.payment_failed":
            try:
                process_failed_payment(provider_ref)
            except ValidationError as e:
                return error_response('PROCESS_FAILED', str(e), status=status.HTTP_400_BAD_REQUEST)

        return success_response({'received': True})


class IyzicoWebhookView(APIView):
    """Unauthenticated callback endpoint for Iyzico webhook notifications."""
    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key='ip', rate='30/m', method='POST', block=True))
    def post(self, request):
        payload = request.body
        signature = request.headers.get('X-IYZ-SIGNATURE-V3')
        secret_key = getattr(settings, 'IYZICO_SECRET_KEY', '')

        if not secret_key:
            logger.critical("Iyzico webhook secret is not configured.")
            return error_response(
                'WEBHOOK_NOT_CONFIGURED',
                'Iyzico webhook verification is not configured.',
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if not signature:
            return error_response(
                'INVALID_SIGNATURE',
                'Iyzico V3 signature header is required.',
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            event = json.loads(payload.decode('utf-8'))
        except Exception:
            return error_response('INVALID_PAYLOAD', 'Could not parse payload.', status=status.HTTP_400_BAD_REQUEST)

        required_fields = ('iyziEventType', 'iyziPaymentId', 'token', 'paymentConversationId', 'status')
        if any(event.get(field) is None for field in required_fields):
            return error_response(
                'INVALID_EVENT_DATA',
                'Iyzico webhook is missing required V3 signature fields.',
                status=status.HTTP_400_BAD_REQUEST,
            )

        signature_payload = ''.join(
            str(event[field])
            for field in required_fields
        )
        expected_signature = hmac.new(
            secret_key.encode('utf-8'),
            f"{secret_key}{signature_payload}".encode('utf-8'),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected_signature, signature):
            logger.warning("Iyzico webhook signature verification failed.")
            return error_response('INVALID_SIGNATURE', 'Signature verification failed.', status=status.HTTP_400_BAD_REQUEST)

        token = event['token']
        payment_status = event['status']

        if not token:
            return error_response('INVALID_EVENT_DATA', 'Missing token reference.', status=status.HTTP_400_BAD_REQUEST)

        logger.info(f"Received Iyzico webhook callback for token {token} with status {payment_status}")

        # In Iyzico, successful payments are typically represented by 'SUCCESS' status
        if payment_status == 'SUCCESS' or payment_status == 'success':
            try:
                process_successful_payment(token)
            except ValidationError as e:
                return error_response('PROCESS_FAILED', str(e), status=status.HTTP_400_BAD_REQUEST)
        elif payment_status == 'FAILURE' or payment_status == 'failure':
            try:
                process_failed_payment(token)
            except ValidationError as e:
                return error_response('PROCESS_FAILED', str(e), status=status.HTTP_400_BAD_REQUEST)

        return success_response({'received': True})
