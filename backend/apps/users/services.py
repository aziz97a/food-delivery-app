"""Business logic for user authentication and phone verification.

All business logic lives here — never in views or serializers.
"""
import logging
import random
import string

import redis as redis_lib
from django.conf import settings
from django.contrib.auth import get_user_model

logger = logging.getLogger(__name__)

User = get_user_model()


def _get_redis_client():
    """Get a Redis client connection."""
    return redis_lib.from_url(settings.REDIS_URL, decode_responses=True)


def register_user(validated_data: dict) -> 'User':
    """Create a new user account.
    
    Args:
        validated_data: Validated registration data from RegisterSerializer.
    
    Returns:
        The newly created User instance.
    """
    password = validated_data.pop('password')
    user = User(**validated_data)
    user.set_password(password)
    user.save()

    logger.info(f"New user registered: {user.username} ({user.role})")
    return user


def generate_otp(phone: str) -> str:
    """Generate a 6-digit OTP and store it in Redis with a 5-minute TTL.
    
    Args:
        phone: The phone number to send the OTP to.
    
    Returns:
        The generated OTP code.
    
    Raises:
        ValueError: If the phone number is locked out due to too many attempts.
    """
    r = _get_redis_client()
    lockout_key = f"otp_lockout:{phone}"

    # Check if locked out
    if r.exists(lockout_key):
        ttl = r.ttl(lockout_key)
        raise ValueError(
            f"Too many OTP attempts. Please try again in {ttl} seconds."
        )

    # Generate 6-digit OTP
    otp = ''.join(random.choices(string.digits, k=settings.OTP_LENGTH))

    # Store in Redis with TTL
    otp_key = f"otp:{phone}"
    attempts_key = f"otp_attempts:{phone}"

    r.setex(otp_key, settings.OTP_TTL_SECONDS, otp)
    r.delete(attempts_key)  # Reset attempts on new OTP

    # In production, send via Twilio
    # For development, log to console
    logger.info(f"OTP for {phone}: {otp}")
    _send_otp_sms(phone, otp)

    return otp


def verify_otp(phone: str, code: str) -> bool:
    """Verify an OTP code against the stored value in Redis.
    
    Enforces a maximum of 3 verification attempts before lockout.
    
    Args:
        phone: The phone number to verify.
        code: The OTP code submitted by the user.
    
    Returns:
        True if the OTP is valid.
    
    Raises:
        ValueError: If the OTP is invalid, expired, or attempts exhausted.
    """
    r = _get_redis_client()

    otp_key = f"otp:{phone}"
    attempts_key = f"otp_attempts:{phone}"
    lockout_key = f"otp_lockout:{phone}"

    # Check lockout
    if r.exists(lockout_key):
        raise ValueError("Account locked due to too many failed attempts.")

    # Get stored OTP
    stored_otp = r.get(otp_key)
    if not stored_otp:
        raise ValueError("OTP has expired or was not generated. Please request a new one.")

    # Increment attempts
    attempts = r.incr(attempts_key)
    r.expire(attempts_key, settings.OTP_TTL_SECONDS)

    if attempts > settings.OTP_MAX_ATTEMPTS:
        # Lock out for 15 minutes
        r.setex(lockout_key, 900, "locked")
        r.delete(otp_key)
        r.delete(attempts_key)
        raise ValueError("Too many failed attempts. Account locked for 15 minutes.")

    if stored_otp != code:
        remaining = settings.OTP_MAX_ATTEMPTS - attempts
        raise ValueError(
            f"Invalid OTP code. {remaining} attempt(s) remaining."
        )

    # OTP is valid — clean up
    r.delete(otp_key)
    r.delete(attempts_key)

    # Mark user as verified
    try:
        user = User.objects.get(phone=phone)
        user.is_verified = True
        user.save(update_fields=['is_verified'])
        logger.info(f"Phone verified for user: {user.username}")
    except User.DoesNotExist:
        raise ValueError("No user found with this phone number.")

    return True


def _send_otp_sms(phone: str, otp: str):
    """Send OTP via Twilio SMS.
    
    In development (when TWILIO_ACCOUNT_SID is empty), this is a no-op
    and the OTP is logged to the console instead.
    """
    twilio_sid = getattr(settings, 'TWILIO_ACCOUNT_SID', None)
    if not twilio_sid:
        logger.info(f"[DEV] OTP SMS to {phone}: {otp}")
        return

    try:
        from twilio.rest import Client
        client = Client(settings.TWILIO_ACCOUNT_SID, settings.TWILIO_AUTH_TOKEN)
        client.messages.create(
            body=f"Your Food Delivery verification code is: {otp}",
            from_=settings.TWILIO_FROM_NUMBER,
            to=phone,
        )
        logger.info(f"OTP SMS sent to {phone}")
    except Exception as e:
        logger.error(f"Failed to send OTP SMS to {phone}: {e}")
        raise
