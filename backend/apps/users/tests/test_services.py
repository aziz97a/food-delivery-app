"""Tests for user services (OTP generation and verification)."""
import pytest
from unittest.mock import patch, MagicMock

from apps.users.models import User
from apps.users.services import generate_otp, verify_otp


class MockRedis:
    """In-memory mock for Redis operations used in OTP services."""

    def __init__(self):
        self._store = {}
        self._ttls = {}

    def get(self, key):
        return self._store.get(key)

    def setex(self, key, ttl, value):
        self._store[key] = value
        self._ttls[key] = ttl

    def delete(self, key):
        self._store.pop(key, None)
        self._ttls.pop(key, None)

    def exists(self, key):
        return key in self._store

    def incr(self, key):
        self._store[key] = int(self._store.get(key, 0)) + 1
        return self._store[key]

    def expire(self, key, ttl):
        self._ttls[key] = ttl

    def ttl(self, key):
        return self._ttls.get(key, -1)


@pytest.fixture
def mock_redis():
    """Patch the Redis client with an in-memory mock."""
    mock = MockRedis()
    with patch('apps.users.services._get_redis_client', return_value=mock):
        yield mock


@pytest.fixture
def verified_user(db):
    """Create a user for OTP verification tests."""
    return User.objects.create_user(
        username='otpuser',
        email='otp@test.com',
        password='testpass123',
        phone='+5555555555',
        role='customer',
    )


@pytest.mark.django_db
class TestGenerateOTP:
    """Tests for OTP generation."""

    def test_otp_is_generated_and_stored(self, mock_redis):
        """OTP is generated and stored in Redis with correct key."""
        otp = generate_otp('+5555555555')
        assert len(otp) == 6
        assert otp.isdigit()
        assert mock_redis.get('otp:+5555555555') == otp

    def test_otp_locked_out_user_raises(self, mock_redis):
        """Locked out phone numbers cannot generate new OTPs."""
        mock_redis.setex('otp_lockout:+5555555555', 900, 'locked')
        with pytest.raises(ValueError, match='Too many OTP attempts'):
            generate_otp('+5555555555')


@pytest.mark.django_db
class TestVerifyOTP:
    """Tests for OTP verification."""

    def test_correct_otp_verifies_user(self, mock_redis, verified_user):
        """Valid OTP marks user as verified."""
        mock_redis.setex('otp:+5555555555', 300, '123456')
        result = verify_otp('+5555555555', '123456')
        assert result is True

        verified_user.refresh_from_db()
        assert verified_user.is_verified is True

    def test_wrong_otp_raises(self, mock_redis, verified_user):
        """Invalid OTP code raises ValueError."""
        mock_redis.setex('otp:+5555555555', 300, '123456')
        with pytest.raises(ValueError, match='Invalid OTP code'):
            verify_otp('+5555555555', '000000')

    def test_expired_otp_raises(self, mock_redis, verified_user):
        """Expired (missing) OTP raises ValueError."""
        # No OTP in Redis = expired
        with pytest.raises(ValueError, match='OTP has expired'):
            verify_otp('+5555555555', '123456')

    def test_lockout_after_max_attempts(self, mock_redis, verified_user):
        """After 3 wrong attempts, user is locked out."""
        mock_redis.setex('otp:+5555555555', 300, '123456')

        # Make 3 wrong attempts
        for i in range(3):
            try:
                verify_otp('+5555555555', '000000')
            except ValueError:
                pass

        # 4th attempt should trigger lockout
        with pytest.raises(ValueError, match='Too many failed attempts'):
            verify_otp('+5555555555', '123456')
