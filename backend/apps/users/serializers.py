"""Serializers for user registration, authentication, and profile management.

Serializers handle validation and representation only.
Business logic lives in services.py.
"""
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    """Serializer for user registration.
    
    Requires username, email, password, phone, and role.
    Password is validated against Django's password validators.
    """
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        validators=[validate_password],
        style={'input_type': 'password'},
    )
    password_confirm = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'},
    )

    class Meta:
        model = User
        fields = ('username', 'email', 'password', 'password_confirm',
                  'phone', 'role', 'first_name', 'last_name')
        extra_kwargs = {
            'email': {'required': True},
            'role': {'required': True},
            'phone': {'required': True},
        }

    def validate(self, attrs):
        """Ensure passwords match."""
        if attrs['password'] != attrs.pop('password_confirm'):
            raise serializers.ValidationError(
                {'password_confirm': 'Passwords do not match.'}
            )
        return attrs

    def validate_role(self, value):
        """Only allow customer and restaurant roles at registration.
        
        Drivers are created by admins.
        """
        if value not in ('customer', 'restaurant'):
            raise serializers.ValidationError(
                'Registration is only available for customer and restaurant roles.'
            )
        return value


class LoginSerializer(serializers.Serializer):
    """Serializer for user login."""
    username = serializers.CharField()
    password = serializers.CharField(
        write_only=True,
        style={'input_type': 'password'},
    )

    def validate(self, attrs):
        """Authenticate the user."""
        request = self.context.get('request')
        user = authenticate(
            request=request,
            username=attrs['username'],
            password=attrs['password'],
        )
        if not user:
            raise serializers.ValidationError(
                'Invalid credentials. Please check your username and password.'
            )
        if not user.is_active:
            raise serializers.ValidationError('This account has been deactivated.')
        attrs['user'] = user
        return attrs


class UserSerializer(serializers.ModelSerializer):
    """Serializer for viewing and updating user profile."""

    class Meta:
        model = User
        fields = ('id', 'username', 'email', 'phone', 'role',
                  'first_name', 'last_name', 'avatar', 'is_verified',
                  'created_at', 'updated_at')
        read_only_fields = ('id', 'role', 'is_verified', 'created_at', 'updated_at')


class PhoneVerifySerializer(serializers.Serializer):
    """Serializer for phone OTP verification."""
    phone = serializers.CharField(max_length=20)
    otp_code = serializers.CharField(max_length=6, min_length=6)


class ResendOTPSerializer(serializers.Serializer):
    """Serializer for resending OTP code."""
    phone = serializers.CharField(max_length=20)
