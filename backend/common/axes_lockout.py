"""Custom django-axes lockout handler.

Returns a JSON error response in the standard API envelope format
instead of the default HTML page when a user is locked out due to
too many failed login attempts.
"""
from django.http import JsonResponse


def axes_lockout_response(request, credentials, *args, **kwargs):
    """Return a JSON 403 response when django-axes locks out a user.

    This callable is referenced via AXES_LOCKOUT_CALLABLE in settings.
    """
    return JsonResponse(
        {
            'status': 'error',
            'code': 'ACCOUNT_LOCKED',
            'message': 'Too many failed login attempts. Please try again later.',
            'details': {},
        },
        status=403,
    )
