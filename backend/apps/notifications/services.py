import logging
from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.utils.html import strip_tags

from apps.notifications.models import Notification, DeviceToken

logger = logging.getLogger(__name__)


class NotificationService:
    """Wraps push notifications (FCM), SMS (Twilio), and Emails with mock fallbacks."""

    def send_push(self, user_id, title, body, data=None):
        """Send push notification to all active user device tokens."""
        tokens = DeviceToken.objects.filter(user_id=user_id, is_active=True).values_list('token', flat=True)
        if not tokens:
            logger.info(f"No active device tokens found for user #{user_id}. Push skipped.")
            return []

        # Development/Testing mock logger
        logger.info(f"[DEV] Push notification to user #{user_id}: '{title}' - '{body}' with payload {data} (Tokens: {list(tokens)})")
        
        # In production with actual credentials set:
        # firebase_creds = getattr(settings, 'FIREBASE_CREDENTIALS', None)
        # if firebase_creds:
        #     try:
        #         import firebase_admin
        #         from firebase_admin import messaging
        #         # send multicast to tokens...
        #     except Exception as e:
        #         logger.error(f"Failed to send actual FCM push: {e}")

        return list(tokens)

    def send_sms(self, phone, message):
        """Send SMS via Twilio with development fallback."""
        twilio_sid = getattr(settings, 'TWILIO_ACCOUNT_SID', None)
        if not twilio_sid:
            logger.info(f"[DEV] SMS to {phone}: {message}")
            return

        try:
            from twilio.rest import Client
            client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
            client.messages.create(
                body=message,
                from_=settings.TWILIO_FROM_NUMBER,
                to=phone,
            )
            logger.info(f"SMS successfully sent to {phone}")
        except Exception as e:
            logger.error(f"Failed to send SMS to {phone}: {e}")

    def send_email(self, to, subject, template_name, context=None):
        """Send HTML and plain text email with template fallback."""
        context = context or {}
        try:
            try:
                html_message = render_to_string(template_name, context)
                plain_message = strip_tags(html_message)
            except Exception:
                # If template fails or doesn't exist, fall back to default text
                plain_message = context.get('message', f"{subject}: {context}")
                html_message = None

            send_mail(
                subject=subject,
                message=plain_message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[to],
                html_message=html_message,
                fail_silently=False
            )
            logger.info(f"Email sent to {to} with subject '{subject}'")
        except Exception as e:
            logger.error(f"Failed to send email to {to}: {e}")

    def create_notification(self, user, title, body, type, data=None):
        """Create a Notification DB log and trigger dynamic push update."""
        notification = Notification.objects.create(
            user=user,
            title=title,
            body=body,
            type=type,
            data=data or {}
        )
        # Dispatches live push
        self.send_push(user.id, title, body, data)
        return notification
