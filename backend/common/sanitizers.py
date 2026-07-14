"""Input sanitization utilities.

Provides DRF serializer fields and helper functions that automatically
strip HTML tags from user-submitted text to prevent stored XSS attacks.
Uses the `nh3` library (Rust-based, successor to bleach).
"""
import nh3
from rest_framework import serializers


def sanitize_text(value):
    """Strip ALL HTML tags from the given string.

    Args:
        value: The input string to sanitize.

    Returns:
        A clean string with all HTML tags removed.
        Returns the original value unchanged if it is not a string.
    """
    if not isinstance(value, str):
        return value
    # nh3.clean with empty tags set strips all HTML tags
    return nh3.clean(value, tags=set())


class SanitizedCharField(serializers.CharField):
    """CharField that automatically strips HTML tags from input."""

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        return sanitize_text(value)


class SanitizedTextField(serializers.CharField):
    """TextField (multi-line) that automatically strips HTML tags from input.

    Functionally identical to SanitizedCharField but semantically
    indicates a multi-line text field (e.g., comments, descriptions).
    """

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        return sanitize_text(value)
