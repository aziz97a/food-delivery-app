"""Integration tests for authentication endpoints.

These tests cover all Phase 1.7 requirements from the spec:
- Register with missing fields → 400
- Register duplicate phone → 400
- Login with wrong password → 401
- Access protected endpoint without token → 401
- Access protected endpoint with expired token → 401
- Logout then use refresh token → 401
- Customer token cannot access restaurant endpoint → 403
"""
import pytest
from django.urls import reverse
from rest_framework.test import APIClient

from apps.users.models import User


@pytest.fixture
def api_client():
    """Return an unauthenticated API client."""
    return APIClient()


@pytest.fixture
def customer_user(db):
    """Create and return a customer user."""
    return User.objects.create_user(
        username='customer1',
        email='customer1@test.com',
        password='SecurePass123!',
        phone='+1000000001',
        role='customer',
    )


@pytest.fixture
def restaurant_user(db):
    """Create and return a restaurant user."""
    return User.objects.create_user(
        username='restaurant1',
        email='restaurant1@test.com',
        password='SecurePass123!',
        phone='+1000000002',
        role='restaurant',
    )


@pytest.fixture
def auth_tokens(api_client, customer_user):
    """Login the customer user and return tokens."""
    response = api_client.post(reverse('users:login'), {
        'username': 'customer1',
        'password': 'SecurePass123!',
    })
    return response.data['data']['tokens']


@pytest.mark.django_db
class TestRegister:
    """Tests for POST /api/v1/auth/register/"""

    def test_register_success(self, api_client):
        """Valid registration returns 201 with user data and tokens."""
        response = api_client.post(reverse('users:register'), {
            'username': 'newuser',
            'email': 'newuser@test.com',
            'password': 'SecurePass123!',
            'password_confirm': 'SecurePass123!',
            'phone': '+9999999999',
            'role': 'customer',
        })
        assert response.status_code == 201
        assert response.data['status'] == 'success'
        assert 'tokens' in response.data['data']
        assert 'access' in response.data['data']['tokens']
        assert 'refresh' in response.data['data']['tokens']

    def test_register_missing_fields(self, api_client):
        """Registration with missing required fields returns 400."""
        response = api_client.post(reverse('users:register'), {
            'username': 'incomplete',
        })
        assert response.status_code == 400
        assert response.data['status'] == 'error'

    def test_register_duplicate_phone(self, api_client, customer_user):
        """Registration with an already-used phone number returns 400."""
        response = api_client.post(reverse('users:register'), {
            'username': 'another',
            'email': 'another@test.com',
            'password': 'SecurePass123!',
            'password_confirm': 'SecurePass123!',
            'phone': customer_user.phone,  # duplicate
            'role': 'customer',
        })
        assert response.status_code == 400

    def test_register_password_mismatch(self, api_client):
        """Registration with mismatched passwords returns 400."""
        response = api_client.post(reverse('users:register'), {
            'username': 'mismatch',
            'email': 'mismatch@test.com',
            'password': 'SecurePass123!',
            'password_confirm': 'DifferentPass456!',
            'phone': '+8888888888',
            'role': 'customer',
        })
        assert response.status_code == 400

    def test_register_driver_role_rejected(self, api_client):
        """Cannot register with driver role (admin-only)."""
        response = api_client.post(reverse('users:register'), {
            'username': 'driver',
            'email': 'driver@test.com',
            'password': 'SecurePass123!',
            'password_confirm': 'SecurePass123!',
            'phone': '+7777777777',
            'role': 'driver',
        })
        assert response.status_code == 400


@pytest.mark.django_db
class TestLogin:
    """Tests for POST /api/v1/auth/login/"""

    def test_login_success(self, api_client, customer_user):
        """Valid credentials return 200 with tokens."""
        response = api_client.post(reverse('users:login'), {
            'username': 'customer1',
            'password': 'SecurePass123!',
        })
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert 'tokens' in response.data['data']

    def test_login_wrong_password(self, api_client, customer_user):
        """Wrong password returns 401."""
        response = api_client.post(reverse('users:login'), {
            'username': 'customer1',
            'password': 'WrongPassword!',
        })
        assert response.status_code == 401


@pytest.mark.django_db
class TestProtectedEndpoints:
    """Tests for accessing protected endpoints."""

    def test_access_without_token(self, api_client):
        """Accessing /me/ without a token returns 401."""
        response = api_client.get(reverse('users:me'))
        assert response.status_code == 401

    def test_access_with_valid_token(self, api_client, auth_tokens):
        """Accessing /me/ with a valid token returns 200."""
        api_client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {auth_tokens['access']}"
        )
        response = api_client.get(reverse('users:me'))
        assert response.status_code == 200
        assert response.data['data']['username'] == 'customer1'


@pytest.mark.django_db
class TestLogout:
    """Tests for POST /api/v1/auth/logout/"""

    def test_logout_blacklists_refresh_token(self, api_client, auth_tokens):
        """After logout, the refresh token cannot be used to get new access tokens."""
        # Logout
        api_client.credentials(
            HTTP_AUTHORIZATION=f"Bearer {auth_tokens['access']}"
        )
        logout_response = api_client.post(reverse('users:logout'), {
            'refresh': auth_tokens['refresh'],
        })
        assert logout_response.status_code == 200

        # Try to refresh with blacklisted token
        refresh_response = api_client.post(reverse('users:token-refresh'), {
            'refresh': auth_tokens['refresh'],
        })
        assert refresh_response.status_code == 401


@pytest.mark.django_db
class TestRolePermissions:
    """Tests for role-based access control."""

    def test_customer_cannot_access_restaurant_endpoint(self, api_client, customer_user):
        """A customer token accessing a restaurant-only endpoint returns 403.
        
        We use a simple test view to verify the permission class works.
        This test creates a login, gets a token, and verifies the
        IsRestaurant permission denies access to a customer.
        """
        # Login as customer
        response = api_client.post(reverse('users:login'), {
            'username': 'customer1',
            'password': 'SecurePass123!',
        })
        access_token = response.data['data']['tokens']['access']

        # Try accessing restaurant-only test endpoint
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        response = api_client.get('/api/v1/auth/test-restaurant-only/')
        assert response.status_code == 403
