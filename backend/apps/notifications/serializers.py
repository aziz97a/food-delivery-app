"""Serializers for the notifications app.

Handles notification listing, device token registration,
and mark-as-read operations.
"""
from rest_framework import serializers

from .models import Notification, DeviceToken


class NotificationSerializer(serializers.ModelSerializer):
    """Read-only serializer for listing and retrieving notifications."""

    class Meta:
        model = Notification
        fields = [
            'id',
            'title',
            'body',
            'type',
            'data',
            'is_read',
            'read_at',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class DeviceTokenSerializer(serializers.ModelSerializer):
    """Serializer for registering and listing FCM device tokens."""

    class Meta:
        model = DeviceToken
        fields = [
            'id',
            'token',
            'device_type',
            'is_active',
            'created_at',
        ]
        read_only_fields = ['id', 'is_active', 'created_at']
        extra_kwargs = {
            'token': {
                'validators': []  # Disable default UniqueValidator to allow upsert in the view
            }
        }

    def validate_token(self, value):
        """Ensure the token is not empty and has a reasonable length."""
        if not value or len(value.strip()) < 10:
            raise serializers.ValidationError(
                'Device token must be at least 10 characters long.'
            )
        return value.strip()

    def validate_device_type(self, value):
        """Ensure the device type is one of the valid choices."""
        valid_types = [choice[0] for choice in DeviceToken.DEVICE_TYPES]
        if value not in valid_types:
            raise serializers.ValidationError(
                f'Invalid device type. Must be one of: {", ".join(valid_types)}'
            )
        return value


class MarkNotificationReadSerializer(serializers.Serializer):
    """Serializer for marking notifications as read (no fields needed)."""
    pass


class UnreadCountSerializer(serializers.Serializer):
    """Serializer for the unread notification count response."""
    unread_count = serializers.IntegerField(read_only=True)
