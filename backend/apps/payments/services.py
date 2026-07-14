import logging
from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from apps.orders.models import Order
from apps.orders.services import transition_order
from .models import Payment
from .providers.stripe import create_payment_intent, refund_payment_intent
from .providers.iyzico import initiate_checkout_form, refund_payment as refund_iyzico_payment

logger = logging.getLogger(__name__)


def initiate_payment(order: Order, provider: str, callback_url=None) -> dict:
    """Initiates a payment for the given order using Stripe or Iyzico.
    
    Verifies that the order is in the PENDING state and has not been successfully paid.
    
    Returns:
        dict: Session details (client_secret/payment_page_url and provider_ref).
    """
    if order.status != Order.Status.PENDING:
        raise ValidationError({'order': f"Cannot pay for an order in {order.status} status."})

    # Check for existing payment
    existing_payment = Payment.objects.filter(order=order).first()
    if existing_payment:
        if existing_payment.status == Payment.Status.PAID:
            raise ValidationError({'order': "Order is already paid."})
        # If pending or failed, delete the old payment intent reference to start fresh
        existing_payment.delete()

    with transaction.atomic():
        if provider == Payment.Provider.STRIPE:
            client_secret, provider_ref = create_payment_intent(order)
            payment = Payment.objects.create(
                order=order,
                provider=provider,
                provider_ref=provider_ref,
                amount=order.total,
                status=Payment.Status.PENDING
            )
            return {
                'provider': provider,
                'provider_ref': provider_ref,
                'client_secret': client_secret,
                'amount': float(payment.amount),
                'status': payment.status
            }
            
        elif provider == Payment.Provider.IYZICO:
            token, payment_page_url = initiate_checkout_form(order, callback_url)
            payment = Payment.objects.create(
                order=order,
                provider=provider,
                provider_ref=token,
                amount=order.total,
                status=Payment.Status.PENDING
            )
            return {
                'provider': provider,
                'provider_ref': token,
                'payment_page_url': payment_page_url,
                'amount': float(payment.amount),
                'status': payment.status
            }
        else:
            raise ValidationError({'provider': f"Invalid payment provider: {provider}."})


def process_successful_payment(provider_ref: str) -> Payment:
    """Updates the Payment status to PAID and transitions the Order to CONFIRMED.
    
    Executes in a single transaction to ensure consistency.
    """
    try:
        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(provider_ref=provider_ref)
            
            if payment.status == Payment.Status.PAID:
                logger.info(f"Payment {provider_ref} is already marked as PAID.")
                return payment

            payment.status = Payment.Status.PAID
            payment.paid_at = timezone.now()
            payment.save()

            # Transition order status to CONFIRMED
            order = payment.order
            transition_order(order, Order.Status.CONFIRMED, actor='system')
            logger.info(f"Payment {provider_ref} verified successfully. Order #{order.id} is CONFIRMED.")
            return payment
    except Payment.DoesNotExist:
        logger.error(f"Payment with provider_ref {provider_ref} not found on successful capture.")
        raise ValidationError({'payment': f"Payment with reference {provider_ref} not found."})


def process_failed_payment(provider_ref: str) -> Payment:
    """Updates the Payment status to FAILED."""
    try:
        with transaction.atomic():
            payment = Payment.objects.select_for_update().get(provider_ref=provider_ref)
            
            if payment.status in (Payment.Status.PAID, Payment.Status.FAILED):
                return payment

            payment.status = Payment.Status.FAILED
            payment.save()
            logger.info(f"Payment {provider_ref} marked as FAILED.")
            return payment
    except Payment.DoesNotExist:
        logger.error(f"Payment with provider_ref {provider_ref} not found on failed capture.")
        raise ValidationError({'payment': f"Payment with reference {provider_ref} not found."})


def refund_payment(order: Order, admin_user) -> Payment:
    """Admin endpoint to refund a paid order.
    
    Refunds the charge at Stripe or Iyzico, marks the Payment as REFUNDED,
    and transitions the Order to CANCELLED.
    """
    if not admin_user.is_staff:
        raise ValidationError({'permission': "Only administrative staff can issue refunds."})

    try:
        payment = order.payment
    except Payment.DoesNotExist:
        raise ValidationError({'payment': "No payment record found for this order."})

    if payment.status != Payment.Status.PAID:
        raise ValidationError({'payment': "Only orders with a PAID payment status can be refunded."})

    with transaction.atomic():
        payment = Payment.objects.select_for_update().get(id=payment.id)
        
        if payment.provider == Payment.Provider.STRIPE:
            refund_payment_intent(payment.provider_ref)
        elif payment.provider == Payment.Provider.IYZICO:
            # For Iyzico, refund transactions require the payment transaction ID.
            # In simple terms, we pass the provider_ref token and the amount.
            refund_iyzico_payment(payment.provider_ref, payment.amount)

        payment.status = Payment.Status.REFUNDED
        payment.save()

        # Cancel the order
        transition_order(order, Order.Status.CANCELLED, actor=admin_user)
        logger.info(f"Order #{order.id} refunded successfully by Admin {admin_user.username}.")
        return payment
