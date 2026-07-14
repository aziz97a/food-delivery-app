"""Development settings."""
from .base import *  # noqa: F401, F403

DEBUG = True

# Allow all hosts in development
ALLOWED_HOSTS = ['*']

# Email backend — log to console
EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# CORS — allow all in development
CORS_ALLOW_ALL_ORIGINS = True
CSRF_TRUSTED_ORIGINS = []

# Add browsable API renderer for development
REST_FRAMEWORK['DEFAULT_RENDERER_CLASSES'] = (  # noqa: F405
    'rest_framework.renderers.JSONRenderer',
    'rest_framework.renderers.BrowsableAPIRenderer',
)

# Override DB engine to standard PostgreSQL for local Windows development.
# GeoDjango's PostGIS backend requires GDAL native DLLs which aren't available
# on Windows without OSGeo4W. Spatial queries (PointField etc.) are only needed
# from Phase 2 onwards. Switch back to postgis in production or when GDAL is installed.
DATABASES['default']['ENGINE'] = 'django.db.backends.postgresql'  # noqa: F405

# Remove django.contrib.gis from INSTALLED_APPS in development (no GDAL on Windows)
# It will be re-enabled in Phase 2 when spatial fields are introduced.
INSTALLED_APPS = [app for app in INSTALLED_APPS if app != 'django.contrib.gis']  # noqa: F405
