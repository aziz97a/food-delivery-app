"""Production settings."""
import sentry_sdk
from django.core.exceptions import ImproperlyConfigured
from urllib.parse import urlparse
from sentry_sdk.integrations.django import DjangoIntegration
from sentry_sdk.integrations.celery import CeleryIntegration
from sentry_sdk.integrations.redis import RedisIntegration

from .base import *  # noqa: F401, F403
from .base import env

DEBUG = False

# Production must fail closed instead of silently running with development or
# placeholder payment credentials.
_required_production_settings = {
    'SECRET_KEY': SECRET_KEY,
    'STRIPE_SECRET_KEY': STRIPE_SECRET_KEY,
    'STRIPE_WEBHOOK_SECRET': STRIPE_WEBHOOK_SECRET,
    'IYZICO_API_KEY': IYZICO_API_KEY,
    'IYZICO_SECRET_KEY': IYZICO_SECRET_KEY,
    'IYZICO_CALLBACK_URL': IYZICO_CALLBACK_URL,
}
_placeholder_values = {'', 'change-me-in-production', 'sk_test_placeholder', 'whsec_placeholder'}
_missing_settings = [
    name for name, value in _required_production_settings.items()
    if value in _placeholder_values
]
if _missing_settings:
    raise ImproperlyConfigured(
        'Missing or placeholder production settings: ' + ', '.join(_missing_settings)
    )
if urlparse(IYZICO_CALLBACK_URL).scheme != 'https':
    raise ImproperlyConfigured('IYZICO_CALLBACK_URL must use HTTPS in production.')

# Security
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
SECURE_REFERRER_POLICY = 'same-origin'
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
SECURE_REDIRECT_EXEMPT = [r'^metrics$']

# Cloudflare R2 storage
AWS_ACCESS_KEY_ID = env('R2_ACCESS_KEY_ID')
AWS_SECRET_ACCESS_KEY = env('R2_SECRET_ACCESS_KEY')
AWS_STORAGE_BUCKET_NAME = env('R2_BUCKET_NAME')
AWS_S3_REGION_NAME = 'auto'
AWS_S3_ENDPOINT_URL = f"https://{env('R2_ACCOUNT_ID')}.r2.cloudflarestorage.com"
AWS_S3_CUSTOM_DOMAIN = env('R2_CUSTOM_DOMAIN', default=None)
AWS_QUERYSTRING_AUTH = True
AWS_S3_SIGNATURE_VERSION = 's3v4'
AWS_DEFAULT_ACL = None

STORAGES = {
    'default': {
        'BACKEND': 'storages.backends.s3boto3.S3Boto3Storage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# Sentry
SENTRY_DSN = env('SENTRY_DSN', default='')
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        integrations=[
            DjangoIntegration(),
            CeleryIntegration(),
            RedisIntegration(),
        ],
        environment='production',
        release=env('APP_VERSION', default='0.0.0'),
        traces_sample_rate=0.1,
        profiles_sample_rate=0.1,
        send_default_pii=False,
    )
