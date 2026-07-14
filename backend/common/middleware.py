"""Custom middleware for the food delivery application."""
from django.utils import translation


SUPPORTED_LANGUAGES = {'en', 'ar', 'tr'}


class LanguageMiddleware:
    """Activate Django translation based on the Accept-Language header.
    
    Reads the Accept-Language header, extracts the primary language code,
    and activates the corresponding Django translation. Supports: en, ar, tr.
    Falls back to English if the requested language is not supported.
    
    This middleware MUST be placed after SecurityMiddleware in the
    MIDDLEWARE setting.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        # Parse Accept-Language header
        # e.g. "ar-SA,ar;q=0.9" → extract "ar"
        raw = request.headers.get('Accept-Language', 'en')
        lang = raw.split(',')[0].split('-')[0].strip().lower()
        lang = lang if lang in SUPPORTED_LANGUAGES else 'en'

        # Activate translation for this request
        translation.activate(lang)
        request.LANGUAGE_CODE = lang

        response = self.get_response(request)

        # Deactivate translation after response
        translation.deactivate()

        return response
