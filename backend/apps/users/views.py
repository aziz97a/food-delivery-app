"""Authentication and user management views.

Views handle HTTP only. All business logic is delegated to services.py.
"""
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView
from rest_framework_simplejwt.exceptions import TokenError

from common.utils import success_response, error_response
from .serializers import (
    RegisterSerializer,
    LoginSerializer,
    UserSerializer,
    PhoneVerifySerializer,
    ResendOTPSerializer,
)
from .services import register_user, generate_otp, verify_otp


class RegisterView(APIView):
    """POST /api/v1/auth/register/ — Register a new user."""
    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key='ip', rate='10/m', method='POST', block=True))
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Registration data is invalid.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = register_user(serializer.validated_data)

        # Generate JWT tokens
        refresh = RefreshToken.for_user(user)
        tokens = {
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }

        return success_response(
            data={
                'user': UserSerializer(user).data,
                'tokens': tokens,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """POST /api/v1/auth/login/ — Authenticate and return JWT tokens."""
    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key='ip', rate='10/m', method='POST', block=True))
    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={'request': request})
        if not serializer.is_valid():
            return error_response(
                code='INVALID_CREDENTIALS',
                message='Invalid credentials. Please check your username and password.',
                details=serializer.errors,
                status=status.HTTP_401_UNAUTHORIZED,
            )

        user = serializer.validated_data['user']
        refresh = RefreshToken.for_user(user)

        return success_response(data={
            'user': UserSerializer(user).data,
            'tokens': {
                'access': str(refresh.access_token),
                'refresh': str(refresh),
            },
        })


class CustomTokenRefreshView(TokenRefreshView):
    """POST /api/v1/auth/refresh/ — Exchange refresh token for new access token."""
    permission_classes = [AllowAny]


class LogoutView(APIView):
    """POST /api/v1/auth/logout/ — Blacklist the refresh token."""
    permission_classes = [IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return error_response(
                code='MISSING_TOKEN',
                message='Refresh token is required.',
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except TokenError:
            return error_response(
                code='INVALID_TOKEN',
                message='Token is invalid or already blacklisted.',
                status=status.HTTP_401_UNAUTHORIZED,
            )

        return success_response(
            data={'message': 'Successfully logged out.'},
            status=status.HTTP_200_OK,
        )


class MeView(APIView):
    """GET/PUT /api/v1/auth/me/ — View or update own profile."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return success_response(data=serializer.data)

    def put(self, request):
        serializer = UserSerializer(
            request.user,
            data=request.data,
            partial=True,
        )
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Profile update data is invalid.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer.save()
        return success_response(data=serializer.data)


class VerifyPhoneView(APIView):
    """POST /api/v1/auth/verify-phone/ — Verify phone number with OTP."""
    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key='ip', rate='10/m', method='POST', block=True))
    def post(self, request):
        serializer = PhoneVerifySerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid verification data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            verify_otp(
                phone=serializer.validated_data['phone'],
                code=serializer.validated_data['otp_code'],
            )
        except ValueError as e:
            return error_response(
                code='OTP_VERIFICATION_FAILED',
                message=str(e),
                status=status.HTTP_400_BAD_REQUEST,
            )

        return success_response(
            data={'message': 'Phone number verified successfully.'},
        )


class ResendOTPView(APIView):
    """POST /api/v1/auth/resend-otp/ — Resend OTP to phone number."""
    permission_classes = [AllowAny]

    @method_decorator(ratelimit(key='ip', rate='10/m', method='POST', block=True))
    def post(self, request):
        serializer = ResendOTPSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid phone number.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            generate_otp(phone=serializer.validated_data['phone'])
        except ValueError as e:
            return error_response(
                code='OTP_GENERATION_FAILED',
                message=str(e),
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        return success_response(
            data={'message': 'OTP sent successfully.'},
        )
