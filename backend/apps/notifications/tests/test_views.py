import pytest
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.notifications.models import Notification, DeviceToken

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        username='customer_notif_view',
        email='customer_nv@test.com',
        password='SecurePass123!',
        phone='+1234567810',
        role='customer'
    )


@pytest.fixture
def other_user(db):
    return User.objects.create_user(
        username='other_notif_view',
        email='other_nv@test.com',
        password='SecurePass123!',
        phone='+1234567811',
        role='customer'
    )


@pytest.fixture
def sample_notifications(customer_user):
    """Create a set of sample notifications for testing."""
    notifications = []
    for i in range(5):
        n = Notification.objects.create(
            user=customer_user,
            title=f'Notification {i + 1}',
            body=f'Body of notification {i + 1}',
            type='order_status_update',
            data={'order_id': i + 100},
        )
        notifications.append(n)
    # Mark first two as read
    for n in notifications[:2]:
        n.is_read = True
        n.save(update_fields=['is_read'])
    return notifications


@pytest.mark.django_db
class TestNotificationListView:
    """Tests for GET /api/v1/notifications/"""

    def test_list_notifications_authenticated(self, api_client, customer_user, sample_notifications):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-list')
        response = api_client.get(url)

        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert len(response.data['data']) == 5

    def test_list_notifications_unauthenticated(self, api_client):
        url = reverse('notifications:notification-list')
        response = api_client.get(url)
        assert response.status_code == 401

    def test_list_notifications_only_own(self, api_client, customer_user, other_user, sample_notifications):
        """A user should only see their own notifications."""
        api_client.force_authenticate(user=other_user)
        url = reverse('notifications:notification-list')
        response = api_client.get(url)

        assert response.status_code == 200
        assert len(response.data['data']) == 0


@pytest.mark.django_db
class TestNotificationDetailView:
    """Tests for GET /api/v1/notifications/{id}/"""

    def test_get_notification_detail(self, api_client, customer_user, sample_notifications):
        api_client.force_authenticate(user=customer_user)
        notification = sample_notifications[0]
        url = reverse('notifications:notification-detail', kwargs={'pk': notification.pk})
        response = api_client.get(url)

        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert response.data['data']['id'] == notification.id
        assert response.data['data']['title'] == notification.title

    def test_get_notification_not_found(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-detail', kwargs={'pk': 99999})
        response = api_client.get(url)

        assert response.status_code == 404
        assert response.data['code'] == 'NOTIFICATION_NOT_FOUND'

    def test_cannot_view_other_users_notification(self, api_client, other_user, sample_notifications):
        """Users should not be able to view another user's notification."""
        api_client.force_authenticate(user=other_user)
        notification = sample_notifications[0]
        url = reverse('notifications:notification-detail', kwargs={'pk': notification.pk})
        response = api_client.get(url)

        assert response.status_code == 404


@pytest.mark.django_db
class TestMarkAsReadView:
    """Tests for POST /api/v1/notifications/{id}/read/"""

    def test_mark_notification_as_read(self, api_client, customer_user, sample_notifications):
        api_client.force_authenticate(user=customer_user)
        # Pick an unread notification (index 2, 3, or 4 are unread)
        notification = sample_notifications[2]
        assert notification.is_read is False

        url = reverse('notifications:notification-read', kwargs={'pk': notification.pk})
        response = api_client.post(url)

        assert response.status_code == 200
        assert response.data['data']['is_read'] is True
        assert response.data['data']['read_at'] is not None

        # Verify in DB
        notification.refresh_from_db()
        assert notification.is_read is True
        assert notification.read_at is not None

    def test_mark_already_read_is_idempotent(self, api_client, customer_user, sample_notifications):
        """Marking an already-read notification should succeed without error."""
        api_client.force_authenticate(user=customer_user)
        notification = sample_notifications[0]  # Already read

        url = reverse('notifications:notification-read', kwargs={'pk': notification.pk})
        response = api_client.post(url)

        assert response.status_code == 200
        assert response.data['data']['is_read'] is True

    def test_mark_nonexistent_notification(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-read', kwargs={'pk': 99999})
        response = api_client.post(url)

        assert response.status_code == 404
        assert response.data['code'] == 'NOTIFICATION_NOT_FOUND'


@pytest.mark.django_db
class TestMarkAllReadView:
    """Tests for POST /api/v1/notifications/read-all/"""

    def test_mark_all_as_read(self, api_client, customer_user, sample_notifications):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-read-all')
        response = api_client.post(url)

        assert response.status_code == 200
        assert response.data['data']['updated_count'] == 3  # 3 were unread

        # Verify all are now read
        unread_count = Notification.objects.filter(
            user=customer_user, is_read=False
        ).count()
        assert unread_count == 0

    def test_mark_all_read_when_none_unread(self, api_client, customer_user):
        """Should return 0 updated_count when there are no unread notifications."""
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-read-all')
        response = api_client.post(url)

        assert response.status_code == 200
        assert response.data['data']['updated_count'] == 0


@pytest.mark.django_db
class TestUnreadCountView:
    """Tests for GET /api/v1/notifications/unread-count/"""

    def test_unread_count(self, api_client, customer_user, sample_notifications):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-unread-count')
        response = api_client.get(url)

        assert response.status_code == 200
        assert response.data['data']['unread_count'] == 3

    def test_unread_count_zero(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:notification-unread-count')
        response = api_client.get(url)

        assert response.status_code == 200
        assert response.data['data']['unread_count'] == 0


@pytest.mark.django_db
class TestDeviceTokenView:
    """Tests for POST/GET /api/v1/notifications/device-token/"""

    def test_register_device_token(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:device-token')
        response = api_client.post(url, {
            'token': 'FCM_TOKEN_12345_VALID_TOKEN_STRING',
            'device_type': 'ios',
        }, format='json')

        assert response.status_code == 201
        assert response.data['data']['token'] == 'FCM_TOKEN_12345_VALID_TOKEN_STRING'
        assert response.data['data']['device_type'] == 'ios'

    def test_register_duplicate_token_returns_existing(self, api_client, customer_user):
        """Registering the same token twice should update, not create a duplicate."""
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:device-token')

        # First registration
        api_client.post(url, {
            'token': 'DUPLICATE_FCM_TOKEN_123',
            'device_type': 'ios',
        }, format='json')

        # Second registration with same token
        response = api_client.post(url, {
            'token': 'DUPLICATE_FCM_TOKEN_123',
            'device_type': 'android',  # Different type
        }, format='json')

        assert response.status_code == 200
        # Should still be one record
        assert DeviceToken.objects.filter(token='DUPLICATE_FCM_TOKEN_123').count() == 1

    def test_register_invalid_token(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:device-token')
        response = api_client.post(url, {
            'token': 'short',  # Too short
            'device_type': 'ios',
        }, format='json')

        assert response.status_code == 400
        assert response.data['code'] == 'VALIDATION_ERROR'

    def test_list_device_tokens(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        DeviceToken.objects.create(
            user=customer_user,
            token='TOKEN_LIST_1_LONGSTRING',
            device_type='ios',
        )
        DeviceToken.objects.create(
            user=customer_user,
            token='TOKEN_LIST_2_LONGSTRING',
            device_type='android',
        )

        url = reverse('notifications:device-token')
        response = api_client.get(url)

        assert response.status_code == 200
        assert len(response.data['data']) == 2

    def test_register_device_token_unauthenticated(self, api_client):
        url = reverse('notifications:device-token')
        response = api_client.post(url, {
            'token': 'FCM_TOKEN_UNAUTH_TEST',
            'device_type': 'web',
        }, format='json')

        assert response.status_code == 401


@pytest.mark.django_db
class TestDeviceTokenDeleteView:
    """Tests for DELETE /api/v1/notifications/device-token/{id}/"""

    def test_deactivate_device_token(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        token = DeviceToken.objects.create(
            user=customer_user,
            token='TOKEN_TO_DELETE_LONGSTR',
            device_type='ios',
        )

        url = reverse('notifications:device-token-delete', kwargs={'pk': token.pk})
        response = api_client.delete(url)

        assert response.status_code == 200
        token.refresh_from_db()
        assert token.is_active is False

    def test_deactivate_nonexistent_token(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        url = reverse('notifications:device-token-delete', kwargs={'pk': 99999})
        response = api_client.delete(url)

        assert response.status_code == 404
        assert response.data['code'] == 'DEVICE_TOKEN_NOT_FOUND'

    def test_cannot_deactivate_other_users_token(self, api_client, customer_user, other_user):
        """A user should not be able to deactivate another user's token."""
        token = DeviceToken.objects.create(
            user=customer_user,
            token='OTHER_USER_TOKEN_LONG',
            device_type='android',
        )

        api_client.force_authenticate(user=other_user)
        url = reverse('notifications:device-token-delete', kwargs={'pk': token.pk})
        response = api_client.delete(url)

        assert response.status_code == 404

        # Token should still be active
        token.refresh_from_db()
        assert token.is_active is True
