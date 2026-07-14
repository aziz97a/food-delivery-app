import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from apps.notifications.models import Notification, DeviceToken
from apps.notifications.services import NotificationService

User = get_user_model()


@pytest.fixture
def test_user(db):
    return User.objects.create_user(
        username='customer_notif',
        email='customer_notif@test.com',
        password='SecurePass123!',
        phone='+1234567894',
        role='customer'
    )


@pytest.mark.django_db
class TestNotificationService:
    """Test suite for NotificationService wrapper."""

    def test_create_notification_record(self, test_user):
        service = NotificationService()
        notification = service.create_notification(
            user=test_user,
            title="Hello",
            body="World",
            type="info",
            data={"key": "val"}
        )
        
        assert notification.id is not None
        assert notification.user == test_user
        assert notification.title == "Hello"
        assert notification.body == "World"
        assert notification.type == "info"
        assert notification.data == {"key": "val"}

        # Verify it exists in DB
        db_notif = Notification.objects.get(id=notification.id)
        assert db_notif.title == "Hello"

    def test_send_push_no_tokens(self, test_user):
        service = NotificationService()
        tokens = service.send_push(
            user_id=test_user.id,
            title="Push Title",
            body="Push Body"
        )
        assert tokens == []

    def test_send_push_with_active_tokens(self, test_user):
        # Create device tokens
        DeviceToken.objects.create(user=test_user, token="TOKEN_IOS", device_type="ios", is_active=True)
        DeviceToken.objects.create(user=test_user, token="TOKEN_AND", device_type="android", is_active=True)
        DeviceToken.objects.create(user=test_user, token="TOKEN_INACTIVE", device_type="web", is_active=False)

        service = NotificationService()
        tokens = service.send_push(
            user_id=test_user.id,
            title="Push Title",
            body="Push Body"
        )
        
        assert len(tokens) == 2
        assert "TOKEN_IOS" in tokens
        assert "TOKEN_AND" in tokens
        assert "TOKEN_INACTIVE" not in tokens

    def test_send_email_fallback(self, test_user):
        service = NotificationService()
        service.send_email(
            to=test_user.email,
            subject="Test Subject",
            template_name="non_existent_template.html",
            context={"message": "This is plain text fallback"}
        )
        
        # Verify email is sent using django outbox
        assert len(mail.outbox) == 1
        assert mail.outbox[0].subject == "Test Subject"
        assert mail.outbox[0].to == [test_user.email]
        assert "This is plain text fallback" in mail.outbox[0].body
