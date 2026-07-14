"""Shared utility functions used across all apps.

All API responses MUST use these envelope functions —
never return raw Response objects from views.
"""
from rest_framework.response import Response


def success_response(data, status=200):
    """Return a standardized success response.
    
    Args:
        data: The response payload (dict, list, or primitive).
        status: HTTP status code (default 200).
    
    Returns:
        DRF Response with standard envelope.
    """
    return Response({'status': 'success', 'data': data}, status=status)


def error_response(code, message, details=None, status=400):
    """Return a standardized error response.
    
    Args:
        code: Machine-readable error code (e.g. 'ORDER_NOT_FOUND').
        message: Human-readable error description.
        details: Optional dict with additional error context.
        status: HTTP status code (default 400).
    
    Returns:
        DRF Response with standard error envelope.
    """
    return Response({
        'status': 'error',
        'code': code,
        'message': message,
        'details': details or {},
    }, status=status)
