import logging
import stripe
from django.conf import settings

logger = logging.getLogger(__name__)


def get_stripe_client():
    """Configure and return the Stripe API key."""
    stripe.api_key = settings.STRIPE_SECRET_KEY
    return stripe


def is_mock_mode():
    """Determine if Stripe should run in mock mode."""
    key = getattr(settings, 'STRIPE_SECRET_KEY', '')
    return not key or key == 'sk_test_placeholder'


def create_payment_intent(order):
    """Creates a Stripe PaymentIntent for the given order.
    
    Ensures idempotency by sending an idempotency key equal to f"order-{order.id}".
    
    Returns:
        tuple: (client_secret, provider_ref)
    """
    amount_cents = int(order.total * 100)
    
    if is_mock_mode():
        logger.info(f"[STRIPE MOCK] Creating mock PaymentIntent for Order #{order.id} with amount {amount_cents} cents.")
        client_secret = f"mock_stripe_client_secret_order_{order.id}"
        provider_ref = f"pi_mock_{order.id}"
        return client_secret, provider_ref

    try:
        get_stripe_client()
        intent = stripe.PaymentIntent.create(
            amount=amount_cents,
            currency='usd',
            metadata={'order_id': str(order.id)},
            idempotency_key=f"order-{order.id}"
        )
        logger.info(f"Created Stripe PaymentIntent {intent.id} for Order #{order.id}")
        return intent.client_secret, intent.id
    except Exception as e:
        logger.error(f"Failed to create Stripe PaymentIntent for Order #{order.id}: {e}")
        raise


def refund_payment_intent(provider_ref):
    """Refunds a Stripe PaymentIntent.
    
    Returns:
        dict: Refund payload or mock status response.
    """
    if is_mock_mode() or provider_ref.startswith('pi_mock_'):
        logger.info(f"[STRIPE MOCK] Refunding mock PaymentIntent {provider_ref}")
        return {'status': 'succeeded', 'id': f"re_mock_{provider_ref}"}

    try:
        get_stripe_client()
        refund = stripe.Refund.create(
            payment_intent=provider_ref
        )
        logger.info(f"Refunded Stripe PaymentIntent {provider_ref} -> Refund ID: {refund.id}")
        return refund
    except Exception as e:
        logger.error(f"Failed to refund Stripe PaymentIntent {provider_ref}: {e}")
        raise
