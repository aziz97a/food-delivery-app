import pytest
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.drivers.models import DriverProfile, DriverEarnings
from apps.drivers.serializers import DriverProfileSerializer
from apps.drivers.services import get_nearby_drivers, assign_driver_to_order_step
from apps.orders.models import Order
from apps.restaurants.models import RestaurantProfile
from datetime import time

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def driver_user(db):
    user = User.objects.create_user(
        username='driver1',
        email='driver1@test.com',
        password='SecurePass123!',
        phone='+1234567891',
        role='driver'
    )
    # create profile
    DriverProfile.objects.create(
        user=user,
        vehicle_type='bike',
        license_plate='PLATE1',
        is_available=True,
        is_approved=True,
        current_location="SRID=4326;POINT (32.49 37.87)"
    )
    return user


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        username='customer1',
        email='customer1@test.com',
        password='SecurePass123!',
        phone='+1234567892',
        role='customer'
    )


@pytest.fixture
def restaurant_user(db):
    user = User.objects.create_user(
        username='restaurant_owner',
        email='rest@test.com',
        password='SecurePass123!',
        phone='+1234567893',
        role='restaurant'
    )
    RestaurantProfile.objects.create(
        user=user,
        name="Pizza Palace",
        location="SRID=4326;POINT (32.49 37.87)",
        address="Center",
        cuisine_types=["Pizza"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )
    return user


@pytest.mark.django_db
class TestDriverProfileViews:
    """Tests for driver profile endpoints."""

    def test_get_driver_profile_me(self, api_client, driver_user):
        api_client.force_authenticate(user=driver_user)
        response = api_client.get(reverse('drivers:driver-profile-me'))
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert response.data['data']['license_plate'] == 'PLATE1'
        assert response.data['data']['is_available'] is True

    def test_get_driver_profile_me_not_found(self, api_client):
        # User is driver but has no profile record
        user = User.objects.create_user(
            username='driver_no_profile',
            email='noprofile@test.com',
            password='SecurePass123!',
            phone='+1234567899',
            role='driver'
        )
        api_client.force_authenticate(user=user)
        response = api_client.get(reverse('drivers:driver-profile-me'))
        assert response.status_code == 404
        assert response.data['status'] == 'error'
        assert response.data['code'] == 'PROFILE_NOT_FOUND'

    def test_update_driver_profile_me(self, api_client, driver_user):
        api_client.force_authenticate(user=driver_user)
        response = api_client.patch(reverse('drivers:driver-profile-me'), {
            'license_plate': 'NEWPLATE',
            'current_location': {'lat': 37.88, 'lng': 32.50}
        }, format='json')
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert response.data['data']['license_plate'] == 'NEWPLATE'
        assert response.data['data']['current_location']['lat'] == 37.88
        assert response.data['data']['current_location']['lng'] == 32.50

    def test_toggle_availability(self, api_client, driver_user):
        api_client.force_authenticate(user=driver_user)
        # Toggle to offline
        response = api_client.post(reverse('drivers:driver-toggle-availability'))
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert response.data['data']['is_available'] is False
        
        # Toggle back to online
        response = api_client.post(reverse('drivers:driver-toggle-availability'))
        assert response.status_code == 200
        assert response.data['data']['is_available'] is True

    def test_permissions_denied_for_customer(self, api_client, customer_user):
        api_client.force_authenticate(user=customer_user)
        response = api_client.get(reverse('drivers:driver-profile-me'))
        assert response.status_code == 403


@pytest.mark.django_db
class TestDriverProximityQueries:
    """Tests for the driver proximity search services."""

    def test_get_nearby_drivers(self, driver_user, restaurant_user):
        restaurant = restaurant_user.restaurant_profile
        
        # Center of pizza palace is (32.49 37.87)
        # Driver 1 is at (32.49 37.87) - 0 km away
        drivers = get_nearby_drivers(restaurant.location, radius_km=5.0)
        assert len(drivers) == 1
        assert drivers[0].user == driver_user

        # Create another driver ~23 km away
        far_driver_user = User.objects.create_user(
            username='driver_far', phone='+1999999', role='driver'
        )
        DriverProfile.objects.create(
            user=far_driver_user,
            vehicle_type='car',
            license_plate='PLATE2',
            is_available=True,
            is_approved=True,
            current_location="SRID=4326;POINT (32.70 38.00)"
        )

        # 5 km search should still find only 1 driver
        drivers_5 = get_nearby_drivers(restaurant.location, radius_km=5.0)
        assert len(drivers_5) == 1

        # 25 km search should find both
        drivers_25 = get_nearby_drivers(restaurant.location, radius_km=25.0)
        assert len(drivers_25) == 2


@pytest.mark.django_db
class TestDriverAssignmentTasks:
    """Tests for proximity assignment escalation and Celery integration."""

    def test_escalation_workflow_and_admin_intervention(self, customer_user, restaurant_user):
        # Create staff user to receive admin alerts
        admin_user = User.objects.create_superuser(
            username='admin_staff',
            email='admin@test.com',
            password='SecurePass123!',
            phone='+1888888'
        )

        restaurant = restaurant_user.restaurant_profile
        order = Order.objects.create(
            customer=customer_user,
            restaurant=restaurant,
            status=Order.Status.READY,
            delivery_address="Target",
            delivery_location="SRID=4326;POINT (32.49 37.87)",
            subtotal=20.00,
            delivery_fee=3.00,
            total=23.00
        )

        # Trigger step 1 (5km search) - no driver is available in 5km (yet)
        # In our case, no driver exists yet (we did not create one in this test)
        assign_driver_to_order_step(order.id, radius_km=5.0, attempt=1)
        
        # Trigger step 3 (admin intervention at 15min)
        assign_driver_to_order_step(order.id, radius_km=15.0, attempt=3)
        
        # Admin should receive alert
        from apps.notifications.models import Notification
        notifs = Notification.objects.filter(user=admin_user, type='admin_intervention')
        assert notifs.count() == 1
        assert f"Order #{order.id}" in notifs[0].body
