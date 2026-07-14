import pytest
import json
import base64
import hmac
import hashlib
from unittest.mock import patch
from django.urls import reverse
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import time

from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem
from apps.orders.models import Order
from apps.orders.tasks import auto_cancel_unpaid_order
from apps.payments.models import Payment
from apps.payments.providers.iyzico import generate_iyzico_headers

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def users(db):
    c1 = User.objects.create_user(username='cust1', phone='+1991', email='cust1@example.com', password='Password123!', role='customer', is_verified=True)
    o1 = User.objects.create_user(username='own1', phone='+1992', password='Password123!', role='restaurant')
    admin = User.objects.create_user(username='admin', phone='+1999', password='Password123!', role='customer', is_staff=True)
    return {'customer': c1, 'owner': o1, 'admin': admin}


@pytest.fixture
def restaurant_profile(db, users):
    return RestaurantProfile.objects.create(
        user=users['owner'],
        name="Pizza Shack",
        location="SRID=4326;POINT (32.49 37.87)",
        address="123 Palace Rd",
        cuisine_types=["Pizza"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.fixture
def order(db, users, restaurant_profile):
    return Order.objects.create(
        customer=users['customer'],
        restaurant=restaurant_profile,
        status=Order.Status.PENDING,
        delivery_address='123 Test St',
        delivery_location="SRID=4326;POINT (32.491 37.871)",
        subtotal=20.00,
        delivery_fee=2.50,
        total=22.50
    )


@pytest.mark.django_db
class TestPaymentInitiation:
    """Tests for initiating a payment via REST API."""

    def test_initiate_stripe_payment_success(self, api_client, users, order):
        api_client.force_authenticate(user=users['customer'])
        
        data = {
            'order_id': order.id,
            'provider': 'stripe'
        }
        url = reverse('payments:initiate')
        response = api_client.post(url, data, format='json')
        
        assert response.status_code == 201
        assert response.data['status'] == 'success'
        assert response.data['data']['provider'] == 'stripe'
        assert 'client_secret' in response.data['data']
        assert 'provider_ref' in response.data['data']

        # Verify Payment model is created in PENDING status
        payment = Payment.objects.get(order=order)
        assert payment.status == Payment.Status.PENDING
        assert payment.amount == order.total

    def test_initiate_iyzico_payment_success(self, api_client, users, order):
        api_client.force_authenticate(user=users['customer'])
        
        data = {
            'order_id': order.id,
            'provider': 'iyzico',
            'callback_url': 'http://example.com/callback/'
        }
        url = reverse('payments:initiate')
        response = api_client.post(url, data, format='json')
        assert response.status_code == 201
        assert response.data['status'] == 'success'
        assert response.data['data']['provider'] == 'iyzico'
        assert 'payment_page_url' in response.data['data']
        assert 'provider_ref' in response.data['data']

    def test_initiate_payment_permission_denied(self, api_client, users, order):
        # Authenticate as restaurant owner who doesn't own this order
        api_client.force_authenticate(user=users['owner'])
        
        data = {
            'order_id': order.id,
            'provider': 'stripe'
        }
        response = api_client.post(reverse('payments:initiate'), data, format='json')
        assert response.status_code == 403  # IsCustomer permission fails for restaurant owner

    def test_initiate_payment_already_paid(self, api_client, users, order):
        # Create an existing PAID payment
        Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_test_123',
            amount=order.total,
            status=Payment.Status.PAID,
            paid_at=timezone.now()
        )
        # Transition order to confirmed
        order.status = Order.Status.CONFIRMED
        order.save()

        api_client.force_authenticate(user=users['customer'])
        data = {
            'order_id': order.id,
            'provider': 'stripe'
        }
        response = api_client.post(reverse('payments:initiate'), data, format='json')
        assert response.status_code == 400
        assert response.data['status'] == 'error'

    def test_iyzico_request_uses_v2_hmac_authorization(self):
        payload = '{"locale":"tr"}'
        with patch('django.conf.settings.IYZICO_API_KEY', 'api-key'), patch(
            'django.conf.settings.IYZICO_SECRET_KEY', 'secret-key'
        ):
            headers = generate_iyzico_headers('random-key', '/payment/refund', payload)

        expected_signature = hmac.new(
            b'secret-key', b'random-key/payment/refund{"locale":"tr"}', hashlib.sha256
        ).hexdigest()
        expected_authorization = base64.b64encode(
            f'apiKey:api-key&randomKey:random-key&signature:{expected_signature}'.encode()
        ).decode()
        assert headers['Authorization'] == f'IYZWSv2 {expected_authorization}'
        assert headers['x-iyzi-rnd'] == 'random-key'


@pytest.mark.django_db
class TestPaymentStatus:
    """Tests for checking payment status."""

    def test_get_payment_status_owner(self, api_client, users, order):
        payment = Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_test_123',
            amount=order.total,
            status=Payment.Status.PENDING
        )

        api_client.force_authenticate(user=users['customer'])
        url = reverse('payments:status', kwargs={'order_id': order.id})
        response = api_client.get(url)
        
        assert response.status_code == 200
        assert response.data['data']['status'] == 'pending'
        assert response.data['data']['provider_ref'] == 'pi_test_123'

    def test_get_payment_status_other_user_forbidden(self, api_client, users, order):
        Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_test_123',
            amount=order.total,
            status=Payment.Status.PENDING
        )

        api_client.force_authenticate(user=users['owner'])
        url = reverse('payments:status', kwargs={'order_id': order.id})
        response = api_client.get(url)
        assert response.status_code == 403


@pytest.mark.django_db
class TestWebhooks:
    """Tests for Stripe and Iyzico webhook processing."""

    @patch('stripe.Webhook.construct_event')
    def test_stripe_webhook_succeeded(self, mock_construct_event, api_client, order):
        payment = Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_test_succeeded_123',
            amount=order.total,
            status=Payment.Status.PENDING
        )

        payload = {
            'type': 'payment_intent.succeeded',
            'data': {
                'object': {
                    'id': 'pi_test_succeeded_123'
                }
            }
        }
        
        mock_construct_event.return_value = payload
        url = reverse('payments:stripe_webhook')
        with patch('django.conf.settings.STRIPE_WEBHOOK_SECRET', 'whsec_real_secret'):
            response = api_client.post(url, payload, format='json', HTTP_STRIPE_SIGNATURE='valid_sig')
        
        assert response.status_code == 200
        
        # Verify payment transitioned to PAID
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PAID
        assert payment.paid_at is not None

        # Verify order transitioned to CONFIRMED
        order.refresh_from_db()
        assert order.status == Order.Status.CONFIRMED

    @patch('stripe.Webhook.construct_event')
    def test_stripe_webhook_failed(self, mock_construct_event, api_client, order):
        payment = Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_test_failed_123',
            amount=order.total,
            status=Payment.Status.PENDING
        )

        payload = {
            'type': 'payment_intent.payment_failed',
            'data': {
                'object': {
                    'id': 'pi_test_failed_123'
                }
            }
        }
        
        mock_construct_event.return_value = payload
        url = reverse('payments:stripe_webhook')
        with patch('django.conf.settings.STRIPE_WEBHOOK_SECRET', 'whsec_real_secret'):
            response = api_client.post(url, payload, format='json', HTTP_STRIPE_SIGNATURE='valid_sig')
        assert response.status_code == 200

        # Verify payment status is FAILED
        payment.refresh_from_db()
        assert payment.status == Payment.Status.FAILED

        # Verify order status is still PENDING
        order.refresh_from_db()
        assert order.status == Order.Status.PENDING

    @patch('stripe.Webhook.construct_event')
    def test_stripe_webhook_invalid_signature(self, mock_construct_event, api_client):
        # When stripe.Webhook.construct_event raises SignatureVerificationError
        import stripe
        mock_construct_event.side_effect = stripe.error.SignatureVerificationError("Invalid sig", "sig_header")
        
        with patch('django.conf.settings.STRIPE_WEBHOOK_SECRET', 'whsec_real_secret'):
            url = reverse('payments:stripe_webhook')
            headers = {'HTTP_STRIPE_SIGNATURE': 'invalid_sig'}
            response = api_client.post(url, {'some': 'data'}, format='json', **headers)
            
            assert response.status_code == 400
            assert response.data['code'] == 'INVALID_SIGNATURE'

    def test_stripe_webhook_without_signature_is_rejected(self, api_client):
        with patch('django.conf.settings.STRIPE_WEBHOOK_SECRET', 'whsec_real_secret'):
            response = api_client.post(reverse('payments:stripe_webhook'), {'type': 'payment_intent.succeeded'}, format='json')
        assert response.status_code == 400
        assert response.data['code'] == 'INVALID_SIGNATURE'

    def _iyzico_headers(self, payload, secret='iyzico_test_secret'):
        fields = ('iyziEventType', 'iyziPaymentId', 'token', 'paymentConversationId', 'status')
        body = ''.join(str(payload[field]) for field in fields)
        signature = hmac.new(secret.encode(), f'{secret}{body}'.encode(), hashlib.sha256).hexdigest()
        return {'HTTP_X_IYZ_SIGNATURE_V3': signature}

    def test_iyzico_webhook_success(self, api_client, order):
        payment = Payment.objects.create(
            order=order,
            provider='iyzico',
            provider_ref='iyzico_token_123',
            amount=order.total,
            status=Payment.Status.PENDING
        )

        payload = {
            'iyziEventType': 'CHECKOUT_FORM_AUTH',
            'iyziPaymentId': '123456',
            'token': 'iyzico_token_123',
            'paymentConversationId': str(order.id),
            'status': 'SUCCESS'
        }
        
        url = reverse('payments:iyzico_webhook')
        with patch('django.conf.settings.IYZICO_SECRET_KEY', 'iyzico_test_secret'):
            response = api_client.post(url, payload, format='json', **self._iyzico_headers(payload))
        assert response.status_code == 200

        # Verify statuses updated
        payment.refresh_from_db()
        assert payment.status == Payment.Status.PAID
        order.refresh_from_db()
        assert order.status == Order.Status.CONFIRMED

    def test_iyzico_webhook_invalid_signature(self, api_client):
        with patch('django.conf.settings.IYZICO_SECRET_KEY', 'real_secret'):
            url = reverse('payments:iyzico_webhook')
            headers = {'HTTP_X_IYZ_SIGNATURE_V3': 'bad_sig'}
            response = api_client.post(url, {
                'iyziEventType': 'CHECKOUT_FORM_AUTH',
                'iyziPaymentId': '123456',
                'token': 't1',
                'paymentConversationId': '1',
                'status': 'SUCCESS',
            }, format='json', **headers)
            assert response.status_code == 400
            assert response.data['code'] == 'INVALID_SIGNATURE'

    def test_iyzico_webhook_without_signature_is_rejected(self, api_client):
        with patch('django.conf.settings.IYZICO_SECRET_KEY', 'real_secret'):
            response = api_client.post(reverse('payments:iyzico_webhook'), {}, format='json')
        assert response.status_code == 400
        assert response.data['code'] == 'INVALID_SIGNATURE'


@pytest.mark.django_db
class TestRefunds:
    """Tests for payment refunds (Admin only)."""

    def test_refund_success_stripe(self, api_client, users, order):
        Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_refund_123',
            amount=order.total,
            status=Payment.Status.PAID,
            paid_at=timezone.now()
        )
        order.status = Order.Status.CONFIRMED
        order.save()

        api_client.force_authenticate(user=users['admin'])
        
        # Call refund endpoint
        url = reverse('payments:refund', kwargs={'order_id': order.id})
        response = api_client.post(url)
        
        assert response.status_code == 200
        assert response.data['data']['status'] == 'refunded'

        order.refresh_from_db()
        assert order.status == Order.Status.CANCELLED

    def test_refund_unauthorized_fails(self, api_client, users, order):
        Payment.objects.create(
            order=order,
            provider='stripe',
            provider_ref='pi_refund_123',
            amount=order.total,
            status=Payment.Status.PAID,
            paid_at=timezone.now()
        )
        order.status = Order.Status.CONFIRMED
        order.save()

        api_client.force_authenticate(user=users['customer'])
        url = reverse('payments:refund', kwargs={'order_id': order.id})
        response = api_client.post(url)
        
        assert response.status_code == 403  # IsAdmin fails for normal customer


@pytest.mark.django_db
def test_auto_cancel_unpaid_order_cancels(order):
    # Order is pending and has no payment record
    auto_cancel_unpaid_order(order.id)
    
    order.refresh_from_db()
    assert order.status == Order.Status.CANCELLED


@pytest.mark.django_db
def test_auto_cancel_unpaid_order_does_not_cancel_if_paid(order):
    Payment.objects.create(
        order=order,
        provider='stripe',
        provider_ref='pi_test_unpaid_123',
        amount=order.total,
        status=Payment.Status.PAID,
        paid_at=timezone.now()
    )
    # Even if order status is still PENDING (before webhook updates it), auto-cancel checks if payment is paid
    auto_cancel_unpaid_order(order.id)
    
    order.refresh_from_db()
    # It shouldn't cancel since a paid payment exists
    assert order.status == Order.Status.PENDING
