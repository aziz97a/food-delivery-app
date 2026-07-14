"""Custom DRF exception handler that wraps all errors in the standard envelope.

Every API error response follows this structure:
{
    "status": "error",
    "code": "ERROR_CODE",
    "message": "Human-readable message",
    "details": {}
}
"""
from rest_framework.views import exception_handler
from rest_framework.exceptions import AuthenticationFailed, NotAuthenticated


def custom_exception_handler(exc, context):
    """Wrap all DRF exceptions in the standard error envelope."""
    response = exception_handler(exc, context)

    if response is not None:
        # Determine error code
        if isinstance(exc, (AuthenticationFailed, NotAuthenticated)):
            code = 'AUTHENTICATION_FAILED'
        elif hasattr(exc, 'default_code'):
            code = exc.default_code.upper() if exc.default_code else 'ERROR'
        else:
            code = 'ERROR'

        response.data = {
            'status': 'error',
            'code': code,
            'message': str(exc),
            'details': response.data if isinstance(response.data, dict) else {'errors': response.data},
        }

    return response
