"""Tests for the User model."""
import pytest
from django.db import IntegrityError

from apps.users.models import User


@pytest.mark.django_db
class TestUserModel:
    """Test suite for the custom User model."""

    def test_create_customer_user(self):
        """User can be created with customer role and all required fields."""
        user = User.objects.create_user(
            username='testcustomer',
            email='customer@test.com',
            password='testpass123',
            phone='+1234567890',
            role='customer',
        )
        assert user.pk is not None
        assert user.role == 'customer'
        assert user.phone == '+1234567890'
        assert user.is_verified is False
        assert user.check_password('testpass123')
        assert str(user) == 'testcustomer (Customer)'

    def test_create_restaurant_user(self):
        """User can be created with restaurant role."""
        user = User.objects.create_user(
            username='testrestaurant',
            email='restaurant@test.com',
            password='testpass123',
            phone='+1234567891',
            role='restaurant',
        )
        assert user.role == 'restaurant'
        assert str(user) == 'testrestaurant (Restaurant)'

    def test_create_driver_user(self):
        """User can be created with driver role."""
        user = User.objects.create_user(
            username='testdriver',
            email='driver@test.com',
            password='testpass123',
            phone='+1234567892',
            role='driver',
        )
        assert user.role == 'driver'

    def test_unique_phone_constraint(self):
        """Two users cannot share the same phone number."""
        User.objects.create_user(
            username='user1',
            email='user1@test.com',
            password='testpass123',
            phone='+1111111111',
            role='customer',
        )
        with pytest.raises(IntegrityError):
            User.objects.create_user(
                username='user2',
                email='user2@test.com',
                password='testpass123',
                phone='+1111111111',
                role='customer',
            )

    def test_timestamp_fields_exist(self):
        """User model has created_at and updated_at from TimestampMixin."""
        user = User.objects.create_user(
            username='timeuser',
            email='time@test.com',
            password='testpass123',
            phone='+2222222222',
            role='customer',
        )
        assert user.created_at is not None
        assert user.updated_at is not None

    def test_default_is_verified_false(self):
        """New users are not verified by default."""
        user = User.objects.create_user(
            username='unverified',
            email='unverified@test.com',
            password='testpass123',
            phone='+3333333333',
            role='customer',
        )
        assert user.is_verified is False
