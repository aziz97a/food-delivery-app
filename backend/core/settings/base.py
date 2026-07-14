"""Base settings shared across all environments."""
import os
from datetime import timedelta
from pathlib import Path

import environ

# Build paths
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# Environment
env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ['localhost', '127.0.0.1']),
    ACCESS_TOKEN_LIFETIME_MINUTES=(int, 15),
    REFRESH_TOKEN_LIFETIME_DAYS=(int, 7),
    STRIPE_SECRET_KEY=(str, 'sk_test_placeholder'),
    STRIPE_WEBHOOK_SECRET=(str, 'whsec_placeholder'),
    IYZICO_API_KEY=(str, ''),
    IYZICO_SECRET_KEY=(str, ''),
    IYZICO_BASE_URL=(str, 'https://sandbox.iyzipay.com'),
    IYZICO_CALLBACK_URL=(str, 'http://localhost:8000/api/v1/payments/iyzico/webhook/'),
    CORS_ALLOWED_ORIGINS=(list, []),
    CSRF_TRUSTED_ORIGINS=(list, []),
    TWILIO_ACCOUNT_SID=(str, ''),
    TWILIO_AUTH_TOKEN=(str, ''),
    TWILIO_FROM_NUMBER=(str, ''),
    FIREBASE_CREDENTIALS_JSON=(str, ''),
    APP_VERSION=(str, '0.0.0'),
)
environ.Env.read_env(os.path.join(BASE_DIR.parent, '.env'))

# Security
SECRET_KEY = env('SECRET_KEY')
DEBUG = env('DEBUG')
ALLOWED_HOSTS = env('ALLOWED_HOSTS')

# Stripe Settings
STRIPE_SECRET_KEY = env('STRIPE_SECRET_KEY')
STRIPE_WEBHOOK_SECRET = env('STRIPE_WEBHOOK_SECRET')

# Iyzico Settings
IYZICO_API_KEY = env('IYZICO_API_KEY')
IYZICO_SECRET_KEY = env('IYZICO_SECRET_KEY')
IYZICO_BASE_URL = env('IYZICO_BASE_URL')
IYZICO_CALLBACK_URL = env('IYZICO_CALLBACK_URL')
TWILIO_ACCOUNT_SID = env('TWILIO_ACCOUNT_SID')
TWILIO_AUTH_TOKEN = env('TWILIO_AUTH_TOKEN')
TWILIO_FROM_NUMBER = env('TWILIO_FROM_NUMBER')
FIREBASE_CREDENTIALS_JSON = env('FIREBASE_CREDENTIALS_JSON')
APP_VERSION = env('APP_VERSION')

# Custom User Model — MUST be set before first migration
AUTH_USER_MODEL = 'users.User'

# Application definition
INSTALLED_APPS = [
    # Modeltranslation must be before admin
    'modeltranslation',
    # Django built-in
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.gis',
    'django.contrib.postgres',
    # Third-party
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'django_filters',
    'corsheaders',
    'django_celery_beat',
    'axes',
    'storages',
    'django_prometheus',
    # Local apps
    'apps.users',
    'apps.restaurants',
    'apps.orders',
    'apps.payments',
    'apps.drivers',
    'apps.reviews',
    'apps.promotions',
    'apps.notifications',
    'common',
]

MIDDLEWARE = [
    'django_prometheus.middleware.PrometheusBeforeMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'common.middleware.LanguageMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'axes.middleware.AxesMiddleware',
    'csp.middleware.CSPMiddleware',
    'django_prometheus.middleware.PrometheusAfterMiddleware',
]

ROOT_URLCONF = 'core.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'core.wsgi.application'

# Database — PostGIS
DATABASES = {
    'default': env.db('DATABASE_URL', default='postgis://postgres:postgres@localhost:5432/fooddelivery'),
}
DATABASES['default']['ENGINE'] = 'django.contrib.gis.db.backends.postgis'

# Authentication backends (axes integration)
AUTHENTICATION_BACKENDS = [
    'axes.backends.AxesStandaloneBackend',
    'django.contrib.auth.backends.ModelBackend',
]

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator', 'OPTIONS': {'min_length': 8}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Internationalization
LANGUAGE_CODE = 'en'
LANGUAGES = [
    ('en', 'English'),
    ('ar', 'Arabic'),
    ('tr', 'Turkish'),
]
USE_I18N = True
USE_TZ = True
TIME_ZONE = 'UTC'

# Static files
STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# Media files
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_PAGINATION_CLASS': 'common.pagination.StandardPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_FILTER_BACKENDS': (
        'django_filters.rest_framework.DjangoFilterBackend',
        'rest_framework.filters.SearchFilter',
        'rest_framework.filters.OrderingFilter',
    ),
    'EXCEPTION_HANDLER': 'common.exceptions.custom_exception_handler',
    'DEFAULT_RENDERER_CLASSES': (
        'rest_framework.renderers.JSONRenderer',
    ),
}

# Simple JWT
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=env('ACCESS_TOKEN_LIFETIME_MINUTES')),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=env('REFRESH_TOKEN_LIFETIME_DAYS')),
    'ROTATE_REFRESH_TOKENS': False,
    'BLACKLIST_AFTER_ROTATION': True,
    'ALGORITHM': 'HS256',
    'SIGNING_KEY': SECRET_KEY,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'TOKEN_BLACKLIST_ENABLED': True,
}

# Celery
CELERY_BROKER_URL = env('REDIS_URL', default='redis://localhost:6379/0')
CELERY_RESULT_BACKEND = env('REDIS_URL', default='redis://localhost:6379/0')
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_ACCEPT_CONTENT = ['json']
CELERY_TIMEZONE = 'UTC'
from celery.schedules import crontab

CELERY_BEAT_SCHEDULER = 'django_celery_beat.schedulers:DatabaseScheduler'
CELERY_TASK_ROUTES = {
    'orders.tasks.notify_drivers_ready_order': {'queue': 'high_priority'},
    'payments.tasks.*': {'queue': 'high_priority'},
    'reports.tasks.*': {'queue': 'low_priority'},
}

CELERY_BEAT_SCHEDULE = {
    'generate_daily_restaurant_report': {
        'task': 'apps.orders.tasks.generate_daily_restaurant_report',
        'schedule': crontab(hour=23, minute=0),
    },
    'process_driver_payout': {
        'task': 'apps.orders.tasks.process_driver_payout',
        'schedule': crontab(day_of_week=0, hour=0, minute=0),
    },
    'purge_expired_carts': {
        'task': 'apps.orders.tasks.purge_expired_carts',
        'schedule': crontab(hour=3, minute=0),
    },
    'backup_database_to_r2_daily': {
        'task': 'apps.orders.tasks.backup_db_to_r2',
        'schedule': crontab(hour=2, minute=0),
    },
}

# Redis (for cart, OTP, etc.)
REDIS_URL = env('REDIS_URL', default='redis://localhost:6379/0')

# Cache (used by django-ratelimit and general caching)
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': env('REDIS_URL', default='redis://localhost:6379/1'),
    }
}

# CORS
CORS_ALLOWED_ORIGINS = env('CORS_ALLOWED_ORIGINS')
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = env('CSRF_TRUSTED_ORIGINS')

# Axes (brute-force protection)
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = timedelta(minutes=30)
AXES_LOCKOUT_PARAMETERS = ['username']
AXES_LOCKOUT_CALLABLE = 'common.axes_lockout.axes_lockout_response'
AXES_IPWARE_META_PRECEDENCE_ORDER = [
    'HTTP_X_FORWARDED_FOR',
    'REMOTE_ADDR',
]

# Content Security Policy (django-csp)
CSP_DEFAULT_SRC = ("'self'",)
CSP_SCRIPT_SRC = ("'self'",)
CSP_STYLE_SRC = ("'self'", "'unsafe-inline'")
CSP_IMG_SRC = ("'self'", "data:", "https:")
CSP_FONT_SRC = ("'self'", "https://fonts.gstatic.com")
CSP_CONNECT_SRC = ("'self'",)
CSP_FRAME_ANCESTORS = ("'none'",)
CSP_FORM_ACTION = ("'self'",)

# Rate limiting (django-ratelimit)
RATELIMIT_USE_CACHE = 'default'
RATELIMIT_ENABLE = True

# OTP settings
OTP_LENGTH = 6
OTP_TTL_SECONDS = 300  # 5 minutes
OTP_MAX_ATTEMPTS = 3
