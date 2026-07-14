import logging
import uuid
import hmac
import hashlib
import base64
import json
import httpx
from django.conf import settings

logger = logging.getLogger(__name__)


def is_mock_mode():
    """Determine if Iyzico should run in mock mode."""
    key = getattr(settings, 'IYZICO_API_KEY', '')
    return not key


def generate_iyzico_headers(random_string, uri_path, payload_str):
    """Generate current Iyzico IYZWSv2 HMAC-SHA256 authentication headers."""
    api_key = settings.IYZICO_API_KEY
    secret_key = settings.IYZICO_SECRET_KEY
    
    signature = hmac.new(
        secret_key.encode('utf-8'),
        f"{random_string}{uri_path}{payload_str}".encode('utf-8'),
        hashlib.sha256,
    ).hexdigest()
    authorization_value = base64.b64encode(
        f"apiKey:{api_key}&randomKey:{random_string}&signature:{signature}".encode('utf-8')
    ).decode('utf-8')
    
    return {
        'Authorization': f'IYZWSv2 {authorization_value}',
        'Content-Type': 'application/json',
        'x-iyzi-rnd': random_string,
    }


def initiate_checkout_form(order, callback_url="http://localhost:8000/api/v1/payments/iyzico/webhook/"):
    """Initiates an Iyzico checkout form payment session.
    
    Returns:
        tuple: (token, payment_page_url)
    """
    if is_mock_mode():
        logger.info(f"[IYZICO MOCK] Initializing mock checkout form for Order #{order.id}")
        token = f"iyzico_token_mock_{order.id}"
        payment_page_url = f"https://sandbox.iyzipay.com/checkout/mock/{token}"
        return token, payment_page_url

    payload = {
        'locale': 'tr',
        'conversationId': str(order.id),
        'price': str(order.total),
        'paidPrice': str(order.total),
        'currency': 'TRY',
        'basketId': f"basket_{order.id}",
        'paymentGroup': 'PRODUCT',
        'callbackUrl': callback_url,
        'buyer': {
            'id': str(order.customer.id),
            'name': order.customer.first_name or 'Customer',
            'surname': order.customer.last_name or 'Surname',
            'gsmNumber': order.customer.phone,
            'email': order.customer.email or 'customer@example.com',
            'identityNumber': '11111111111',
            'registrationAddress': order.delivery_address,
            'ip': '127.0.0.1',
            'city': 'Istanbul',
            'country': 'Turkey'
        },
        'shippingAddress': {
            'contactName': order.customer.username,
            'city': 'Istanbul',
            'country': 'Turkey',
            'address': order.delivery_address
        },
        'billingAddress': {
            'contactName': order.customer.username,
            'city': 'Istanbul',
            'country': 'Turkey',
            'address': order.delivery_address
        },
        'basketItems': [
            {
                'id': f"order_item_{item.id}",
                'name': item.menu_item.name,
                'category1': 'Food',
                'itemType': 'PHYSICAL',
                'price': str(item.unit_price * item.quantity)
            } for item in order.items.all()
        ]
    }
    
    payload_str = json.dumps(payload, separators=(',', ':'))
    random_string = str(uuid.uuid4())
    uri_path = '/payment/iyzipay/checkoutform/initialize'
    headers = generate_iyzico_headers(random_string, uri_path, payload_str)
    url = f"{settings.IYZICO_BASE_URL.rstrip('/')}{uri_path}"
    
    try:
        response = httpx.post(url, headers=headers, content=payload_str, timeout=10.0)
        response_data = response.json()
        if response_data.get('status') == 'success':
            token = response_data.get('token')
            payment_page_url = response_data.get('paymentPageUrl')
            return token, payment_page_url
        else:
            error_msg = response_data.get('errorMessage', 'Unknown error')
            logger.error(f"Iyzico initialization failed: {error_msg}")
            raise Exception(f"Iyzico payment initialization failed: {error_msg}")
    except Exception as e:
        logger.error(f"Iyzico API request failed: {e}")
        raise


def refund_payment(provider_ref, amount):
    """Issues a refund request to Iyzico."""
    if is_mock_mode() or provider_ref.startswith('iyzico_token_mock_'):
        logger.info(f"[IYZICO MOCK] Refunding amount {amount} for reference {provider_ref}")
        return {'status': 'success'}

    payload = {
        'locale': 'tr',
        'conversationId': str(uuid.uuid4()),
        'paymentTransactionId': provider_ref,
        'price': str(amount),
        'currency': 'TRY',
        'ip': '127.0.0.1'
    }
    
    payload_str = json.dumps(payload, separators=(',', ':'))
    random_string = str(uuid.uuid4())
    uri_path = '/payment/refund'
    headers = generate_iyzico_headers(random_string, uri_path, payload_str)
    url = f"{settings.IYZICO_BASE_URL.rstrip('/')}{uri_path}"
    
    try:
        response = httpx.post(url, headers=headers, content=payload_str, timeout=10.0)
        response_data = response.json()
        return response_data
    except Exception as e:
        logger.error(f"Iyzico refund request failed: {e}")
        raise
