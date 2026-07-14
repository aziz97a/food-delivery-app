"""Notification views.

Views handle HTTP only — all business logic is delegated to services.py.
Every endpoint explicitly declares its permission_classes.
"""
from django.utils import timezone
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.pagination import StandardPagination
from common.utils import success_response, error_response
from .models import Notification, DeviceToken
from .serializers import (
    NotificationSerializer,
    DeviceTokenSerializer,
)


class NotificationListView(APIView):
    """GET /api/v1/notifications/ — List the authenticated user's notifications (paginated)."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        notifications = Notification.objects.filter(
            user=request.user
        ).select_related('user')

        paginator = StandardPagination()
        page = paginator.paginate_queryset(notifications, request, view=self)
        if page is not None:
            serializer = NotificationSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = NotificationSerializer(notifications, many=True)
        return success_response(serializer.data)


class NotificationDetailView(APIView):
    """GET /api/v1/notifications/{id}/ — Retrieve a single notification."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, user=request.user)
        except Notification.DoesNotExist:
            return error_response(
                code='NOTIFICATION_NOT_FOUND',
                message='Notification not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        return success_response(NotificationSerializer(notification).data)


class MarkAsReadView(APIView):
    """POST /api/v1/notifications/{id}/read/ — Mark a single notification as read."""
    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        try:
            notification = Notification.objects.get(pk=pk, user=request.user)
        except Notification.DoesNotExist:
            return error_response(
                code='NOTIFICATION_NOT_FOUND',
                message='Notification not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        if not notification.is_read:
            notification.is_read = True
            notification.read_at = timezone.now()
            notification.save(update_fields=['is_read', 'read_at', 'updated_at'])

        return success_response(NotificationSerializer(notification).data)


class MarkAllReadView(APIView):
    """POST /api/v1/notifications/read-all/ — Mark all of the user's notifications as read."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        updated_count = Notification.objects.filter(
            user=request.user,
            is_read=False,
        ).update(
            is_read=True,
            read_at=timezone.now(),
        )

        return success_response({
            'message': f'{updated_count} notification(s) marked as read.',
            'updated_count': updated_count,
        })


class UnreadCountView(APIView):
    """GET /api/v1/notifications/unread-count/ — Return the count of unread notifications."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        count = Notification.objects.filter(
            user=request.user,
            is_read=False,
        ).count()

        return success_response({'unread_count': count})


class DeviceTokenView(APIView):
    """POST /api/v1/notifications/device-token/ — Register an FCM device token.

    If the token already exists for another user, reassigns it.
    If the token already exists for the same user, returns the existing record.
    """
    permission_classes = [IsAuthenticated]

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request):
        serializer = DeviceTokenSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid device token data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        token_value = serializer.validated_data['token']
        device_type = serializer.validated_data['device_type']

        # Upsert: update_or_create to handle token reassignment
        device_token, created = DeviceToken.objects.update_or_create(
            token=token_value,
            defaults={
                'user': request.user,
                'device_type': device_type,
                'is_active': True,
            },
        )

        response_status = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return success_response(
            DeviceTokenSerializer(device_token).data,
            status=response_status,
        )

    def get(self, request):
        """GET /api/v1/notifications/device-token/ — List user's registered device tokens."""
        tokens = DeviceToken.objects.filter(user=request.user, is_active=True)
        serializer = DeviceTokenSerializer(tokens, many=True)
        return success_response(serializer.data)


class DeviceTokenDeleteView(APIView):
    """DELETE /api/v1/notifications/device-token/{id}/ — Unregister (deactivate) a device token."""
    permission_classes = [IsAuthenticated]

    def delete(self, request, pk):
        try:
            device_token = DeviceToken.objects.get(pk=pk, user=request.user)
        except DeviceToken.DoesNotExist:
            return error_response(
                code='DEVICE_TOKEN_NOT_FOUND',
                message='Device token not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        device_token.is_active = False
        device_token.save(update_fields=['is_active', 'updated_at'])

        return success_response({'message': 'Device token deactivated.'})
