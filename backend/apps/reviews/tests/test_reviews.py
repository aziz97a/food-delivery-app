import pytest
from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.orders.models import Order
from apps.restaurants.models import RestaurantProfile
from apps.drivers.models import DriverProfile
from apps.reviews.models import Review
from apps.reviews.services import create_review
from datetime import time

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        username='customer_rev',
        email='customer_rev@test.com',
        password='SecurePass123!',
        phone='+1234567895',
        role='customer'
    )


@pytest.fixture
def driver_user(db):
    user = User.objects.create_user(
        username='driver_rev',
        email='driver_rev@test.com',
        password='SecurePass123!',
        phone='+1234567896',
        role='driver'
    )
    DriverProfile.objects.create(
        user=user,
        vehicle_type='car',
        license_plate='PLATE_REV'
    )
    return user


@pytest.fixture
def restaurant_user(db):
    user = User.objects.create_user(
        username='restaurant_rev',
        email='restrev@test.com',
        password='SecurePass123!',
        phone='+1234567897',
        role='restaurant'
    )
    RestaurantProfile.objects.create(
        user=user,
        name="Burger Joint",
        location="SRID=4326;POINT (32.49 37.87)",
        address="Burger St",
        cuisine_types=["Burger"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )
    return user


@pytest.fixture
def delivered_order(customer_user, restaurant_user, driver_user):
    restaurant = restaurant_user.restaurant_profile
    driver = driver_user.driver_profile
    return Order.objects.create(
        customer=customer_user,
        restaurant=restaurant,
        driver=driver,
        status=Order.Status.DELIVERED,
        delivery_address="Home",
        delivery_location="SRID=4326;POINT (32.49 37.87)",
        subtotal=15.00,
        delivery_fee=2.50,
        total=17.50
    )


@pytest.mark.django_db
class TestReviews:
    """Test suite for review creation, views, and score recalculations."""

    def test_create_review_success(self, api_client, customer_user, delivered_order):
        api_client.force_authenticate(user=customer_user)
        url = reverse('reviews:order-review', kwargs={'id': delivered_order.id})
        response = api_client.post(url, {
            'food_rating': 5,
            'delivery_rating': 4,
            'comment': 'Amazing food and fast delivery!'
        }, format='json')
        
        assert response.status_code == 201, response.data
        assert response.data['status'] == 'success'
        assert response.data['data']['food_rating'] == 5
        assert response.data['data']['delivery_rating'] == 4

        # Verify ratings recalculated
        delivered_order.restaurant.refresh_from_db()
        assert float(delivered_order.restaurant.avg_rating) == 5.0

        delivered_order.driver.refresh_from_db()
        assert float(delivered_order.driver.avg_rating) == 4.0

    def test_create_review_not_delivered_fails(self, api_client, customer_user, restaurant_user):
        restaurant = restaurant_user.restaurant_profile
        order = Order.objects.create(
            customer=customer_user,
            restaurant=restaurant,
            status=Order.Status.PREPARING,
            delivery_address="Home",
            delivery_location="SRID=4326;POINT (32.49 37.87)",
            subtotal=15.00,
            delivery_fee=2.50,
            total=17.50
        )
        api_client.force_authenticate(user=customer_user)
        url = reverse('reviews:order-review', kwargs={'id': order.id})
        response = api_client.post(url, {
            'food_rating': 5,
            'delivery_rating': 4
        }, format='json')
        assert response.status_code == 400

    def test_create_review_wrong_customer_fails(self, api_client, delivered_order):
        other_user = User.objects.create_user(
            username='other_cust', phone='+199992', role='customer'
        )
        api_client.force_authenticate(user=other_user)
        url = reverse('reviews:order-review', kwargs={'id': delivered_order.id})
        response = api_client.post(url, {
            'food_rating': 5,
            'delivery_rating': 4
        }, format='json')
        assert response.status_code == 400

    def test_create_duplicate_review_fails(self, api_client, customer_user, delivered_order):
        api_client.force_authenticate(user=customer_user)
        url = reverse('reviews:order-review', kwargs={'id': delivered_order.id})
        
        # First review
        response = api_client.post(url, {'food_rating': 5}, format='json')
        assert response.status_code == 201
        
        # Second review
        response2 = api_client.post(url, {'food_rating': 4}, format='json')
        assert response2.status_code == 400

    def test_list_restaurant_reviews(self, api_client, customer_user, delivered_order):
        # Create a review first
        Review.objects.create(
            order=delivered_order,
            customer=customer_user,
            restaurant=delivered_order.restaurant,
            driver=delivered_order.driver,
            food_rating=5,
            delivery_rating=5,
            comment="Awesome!"
        )

        url = reverse('reviews:restaurant-reviews-list', kwargs={'id': delivered_order.restaurant.id})
        response = api_client.get(url)
        assert response.status_code == 200
        # pagination wrapping checks
        assert response.data['status'] == 'success'
        assert len(response.data['data']) == 1
        assert response.data['data'][0]['comment'] == 'Awesome!'
