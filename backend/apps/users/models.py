"""Custom User model for the food delivery platform.

IMPORTANT: This model MUST be defined before the first Django migration.
AUTH_USER_MODEL = 'users.User' is set in core/settings/base.py.
"""
from django.contrib.auth.models import AbstractUser
from django.db import models

from common.mixins import TimestampMixin


class User(TimestampMixin, AbstractUser):
    """Extended User model with role-based access control.
    
    A single User table stores all three roles (customer, restaurant, driver).
    Role-specific data lives in linked profile models (DriverProfile,
    RestaurantProfile) which are created in their respective apps.
    """
    ROLE_CHOICES = [
        ('customer', 'Customer'),
        ('restaurant', 'Restaurant'),
        ('driver', 'Driver'),
    ]

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES,
        help_text='User role determines access level and available features.',
    )
    phone = models.CharField(
        max_length=20,
        unique=True,
        help_text='Phone number for OTP verification and notifications.',
    )
    avatar = models.ImageField(
        upload_to='avatars/',
        null=True,
        blank=True,
        help_text='User profile photo.',
    )
    is_verified = models.BooleanField(
        default=False,
        help_text='Whether the user has verified their phone number via OTP.',
    )

    class Meta:
        db_table = 'users'
        verbose_name = 'User'
        verbose_name_plural = 'Users'

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"
