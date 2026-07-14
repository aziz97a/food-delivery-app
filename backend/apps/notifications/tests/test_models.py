import pytest
from django.contrib.auth import get_user_model

from apps.notifications.models import Notification, DeviceToken

User = get_user_model()


@pytest.fixture
def test_user(db):
    return User.objects.create_user(
        username='notif_model_user',
        email='notif_model@test.com',
        password='SecurePass123!',
        phone='+1234567801',
        role='customer'
    )


@pytest.mark.django_db
class TestNotificationModel:
    """Tests for the Notification model."""

    def test_create_notification(self, test_user):
        notification = Notification.objects.create(
            user=test_user,
            title='Order Confirmed',
            body='Your order #123 has been confirmed.',
            type='order_status_update',
            data={'order_id': 123},
        )

        assert notification.id is not None
        assert notification.user == test_user
        assert notification.title == 'Order Confirmed'
        assert notification.body == 'Your order #123 has been confirmed.'
        assert notification.type == 'order_status_update'
        assert notification.data == {'order_id': 123}
        assert notification.is_read is False
        assert notification.read_at is None
        assert notification.created_at is not None
        assert notification.updated_at is not None

    def test_notification_str(self, test_user):
        notification = Notification.objects.create(
            user=test_user,
            title='Test Title',
            body='Test Body',
            type='info',
        )
        expected = f"{test_user.username} - Test Title (info)"
        assert str(notification) == expected

    def test_notification_default_ordering(self, test_user):
        """Notifications should be ordered by -created_at (newest first)."""
        n1 = Notification.objects.create(
            user=test_user, title='First', body='Body 1', type='info'
        )
        n2 = Notification.objects.create(
            user=test_user, title='Second', body='Body 2', type='info'
        )
        notifications = list(Notification.objects.filter(user=test_user))
        # n2 created after n1, so it should come first in default ordering
        assert notifications[0].id == n2.id
        assert notifications[1].id == n1.id

    def test_notification_default_data(self, test_user):
        """Default data field should be an empty dict."""
        notification = Notification.objects.create(
            user=test_user,
            title='No Data',
            body='Body',
            type='info',
        )
        assert notification.data == {}


@pytest.mark.django_db
class TestDeviceTokenModel:
    """Tests for the DeviceToken model."""

    def test_create_device_token(self, test_user):
        token = DeviceToken.objects.create(
            user=test_user,
            token='FCM_TOKEN_ABC123_LONGTOKEN',
            device_type='ios',
        )

        assert token.id is not None
        assert token.user == test_user
        assert token.token == 'FCM_TOKEN_ABC123_LONGTOKEN'
        assert token.device_type == 'ios'
        assert token.is_active is True
        assert token.created_at is not None

    def test_device_token_str(self, test_user):
        token = DeviceToken.objects.create(
            user=test_user,
            token='A_VERY_LONG_FCM_TOKEN_STRING_HERE',
            device_type='android',
        )
        result = str(token)
        assert test_user.username in result
        assert 'android' in result

    def test_device_token_unique_constraint(self, test_user):
        """Token field is unique — duplicate tokens should raise IntegrityError."""
        DeviceToken.objects.create(
            user=test_user,
            token='UNIQUE_TOKEN_123',
            device_type='ios',
        )
        from django.db import IntegrityError
        with pytest.raises(IntegrityError):
            DeviceToken.objects.create(
                user=test_user,
                token='UNIQUE_TOKEN_123',
                device_type='android',
            )
