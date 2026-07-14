from rest_framework import status
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from common.permissions import IsDriver
from common.utils import success_response, error_response
from .models import DriverProfile
from .serializers import DriverProfileSerializer


class DriverProfileMeView(APIView):
    """GET/PUT/PATCH /api/v1/driver/profile/me/ — Manage own driver profile."""
    permission_classes = [IsAuthenticated, IsDriver]

    def get(self, request):
        try:
            profile = DriverProfile.objects.select_related('user').get(user=request.user)
            serializer = DriverProfileSerializer(profile)
            return success_response(serializer.data)
        except DriverProfile.DoesNotExist:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Driver profile has not been created yet.',
                status=status.HTTP_404_NOT_FOUND,
            )

    def put(self, request):
        try:
            profile = DriverProfile.objects.select_related('user').get(user=request.user)
            serializer = DriverProfileSerializer(profile, data=request.data)
        except DriverProfile.DoesNotExist:
            serializer = DriverProfileSerializer(data=request.data)

        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid driver profile data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(user=request.user)
        return success_response(serializer.data)

    def patch(self, request):
        try:
            profile = DriverProfile.objects.select_related('user').get(user=request.user)
            serializer = DriverProfileSerializer(profile, data=request.data, partial=True)
        except DriverProfile.DoesNotExist:
            serializer = DriverProfileSerializer(data=request.data, partial=True)

        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid driver profile data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(user=request.user)
        return success_response(serializer.data)


class DriverToggleAvailabilityView(APIView):
    """POST /api/v1/driver/profile/me/toggle-availability/ — Toggle driver online/offline availability."""
    permission_classes = [IsAuthenticated, IsDriver]

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request):
        try:
            profile = DriverProfile.objects.select_related('user').get(user=request.user)
        except DriverProfile.DoesNotExist:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Driver profile has not been created yet.',
                status=status.HTTP_404_NOT_FOUND,
            )

        profile.is_available = not profile.is_available
        profile.save(update_fields=['is_available'])
        return success_response({
            'is_available': profile.is_available,
            'message': f"Availability toggled to {'online' if profile.is_available else 'offline'}."
        })
