import pytest
from datetime import time
from django.urls import reverse
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem
from apps.drivers.models import DriverProfile
from apps.orders.models import Order
from apps.orders.cart import CartService

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def users(db):
    c1 = User.objects.create_user(username='cust1', phone='+1991', password='Password123!', role='customer', is_verified=True)
    o1 = User.objects.create_user(username='own1', phone='+1992', password='Password123!', role='restaurant')
    o2 = User.objects.create_user(username='own2', phone='+1993', password='Password123!', role='restaurant')
    d1 = User.objects.create_user(username='driv1', phone='+1994', password='Password123!', role='driver')
    return {'customer': c1, 'owner': o1, 'other_owner': o2, 'driver': d1}


@pytest.fixture
def restaurant_profile(db, users):
    return RestaurantProfile.objects.create(
        user=users['owner'],
        name="Pizza Shack",
        location="SRID=4326;POINT (32.49 37.87)",
        address="123 Palace Rd",
        cuisine_types=["Pizza"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.fixture
def other_restaurant_profile(db, users):
    return RestaurantProfile.objects.create(
        user=users['other_owner'],
        name="Burger Shack",
        location="SRID=4326;POINT (32.50 37.88)",
        address="456 Palace Rd",
        cuisine_types=["Burgers"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.fixture
def driver_profile(db, users):
    return DriverProfile.objects.create(
        user=users['driver'],
        vehicle_type='bike',
        license_plate='XYZ-123',
        is_available=True,
        current_location="SRID=4326;POINT (32.491 37.871)"
    )


@pytest.fixture
def item(db, restaurant_profile):
    cat = MenuCategory.objects.create(restaurant=restaurant_profile, name="Pizzas")
    return MenuItem.objects.create(
        restaurant=restaurant_profile,
        category=cat,
        name="Margherita",
        description="Tomato & cheese",
        price=10.00
    )


@pytest.mark.django_db
class TestCartEndpoints:
    """Integration tests for Redis cart REST API views."""

    def test_cart_workflow(self, api_client, users, item):
        api_client.force_authenticate(user=users['customer'])
        
        # 1. Get empty cart
        response = api_client.get(reverse('orders:cart'))
        assert response.status_code == 200
        assert len(response.data['data']['items']) == 0

        # 2. Add item to cart
        add_data = {'menu_item_id': item.id, 'quantity': 2}
        response = api_client.post(reverse('orders:cart-item-list-create'), add_data, format='json')
        assert response.status_code == 201
        cart_item_id = list(response.data['data']['items'].keys())[0]

        # 3. Patch quantity
        response = api_client.patch(
            reverse('orders:cart-item-detail', kwargs={'pk': cart_item_id}),
            {'quantity': 4},
            format='json'
        )
        assert response.status_code == 200
        assert response.data['data']['items'][cart_item_id]['quantity'] == 4

        # 4. Clear cart
        response = api_client.delete(reverse('orders:cart'))
        assert response.status_code == 200
        
        # Verify it is empty
        response = api_client.get(reverse('orders:cart'))
        assert len(response.data['data']['items']) == 0


@pytest.mark.django_db
class TestOrderEndpoints:
    """Integration tests for checkout, order details, cancel, and dashboards."""

    def test_checkout_and_history(self, api_client, users, item):
        # Add item to Redis cart first
        cart_service = CartService()
        cart_service.clear(users['customer'].id)
        cart_service.add_item(users['customer'].id, item.id, quantity=1)

        api_client.force_authenticate(user=users['customer'])

        checkout_data = {
            'delivery_address': '456 Delivery St',
            'delivery_location': {'lat': 37.871, 'lng': 32.491}
        }

        # 1. Place order (Checkout)
        response = api_client.post(reverse('orders:order-list-create'), checkout_data, format='json')
        assert response.status_code == 201
        order_id = response.data['data']['id']
        assert response.data['data']['status'] == 'pending'

        # 2. Get order history
        response = api_client.get(reverse('orders:order-list-create'))
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert len(response.data['data']) == 1

        # 3. Get order detail
        response = api_client.get(reverse('orders:order-detail', kwargs={'pk': order_id}))
        assert response.status_code == 200
        assert response.data['data']['delivery_address'] == '456 Delivery St'

    def test_order_cancellation(self, api_client, users, item):
        cart_service = CartService()
        cart_service.clear(users['customer'].id)
        cart_service.add_item(users['customer'].id, item.id, quantity=1)

        api_client.force_authenticate(user=users['customer'])
        checkout_response = api_client.post(reverse('orders:order-list-create'), {
            'delivery_address': '456 Delivery St',
            'delivery_location': {'lat': 37.871, 'lng': 32.491}
        }, format='json')
        order_id = checkout_response.data['data']['id']

        # Cancel order
        cancel_url = reverse('orders:order-cancel', kwargs={'pk': order_id})
        response = api_client.post(cancel_url)
        assert response.status_code == 200
        assert response.data['data']['status'] == 'cancelled'

    def test_customer_cannot_cancel_another_customers_order(self, api_client, users, item):
        cart_service = CartService()
        cart_service.clear(users['customer'].id)
        cart_service.add_item(users['customer'].id, item.id)
        api_client.force_authenticate(user=users['customer'])
        checkout_response = api_client.post(reverse('orders:order-list-create'), {
            'delivery_address': '456 Delivery St',
            'delivery_location': {'lat': 37.871, 'lng': 32.491},
        }, format='json')

        other_customer = get_user_model().objects.create_user(
            username='other_customer', phone='+1995', password='Password123!',
            role='customer', is_verified=True,
        )
        api_client.force_authenticate(user=other_customer)
        response = api_client.post(reverse('orders:order-cancel', kwargs={
            'pk': checkout_response.data['data']['id'],
        }))
        assert response.status_code == 400
        assert 'own orders' in str(response.data['details'])

    def test_unverified_customer_cannot_checkout(self, api_client, users, item):
        unverified_customer = get_user_model().objects.create_user(
            username='unverified_customer', phone='+1996', password='Password123!', role='customer',
        )
        cart_service = CartService()
        cart_service.clear(unverified_customer.id)
        cart_service.add_item(unverified_customer.id, item.id)
        api_client.force_authenticate(user=unverified_customer)
        response = api_client.post(reverse('orders:order-list-create'), {
            'delivery_address': '456 Delivery St',
            'delivery_location': {'lat': 37.871, 'lng': 32.491},
        }, format='json')
        assert response.status_code == 400
        assert 'Phone verification' in str(response.data['details'])

    def test_restaurant_and_driver_dashboards(self, api_client, users, item, driver_profile, other_restaurant_profile):
        # Create an order in pending status
        cart_service = CartService()
        cart_service.clear(users['customer'].id)
        cart_service.add_item(users['customer'].id, item.id, quantity=1)

        api_client.force_authenticate(user=users['customer'])
        checkout_response = api_client.post(reverse('orders:order-list-create'), {
            'delivery_address': '456 Delivery St',
            'delivery_location': {'lat': 37.871, 'lng': 32.491}
        }, format='json')
        order_id = checkout_response.data['data']['id']

        # 1. Restaurant owner views dashboard
        api_client.force_authenticate(user=users['owner'])
        response = api_client.get(reverse('orders:restaurant-order-list'))
        assert response.status_code == 200
        assert len(response.data['data']) == 1

        # Other restaurant owner tries to view -> returns 404/empty because they have no orders
        api_client.force_authenticate(user=users['other_owner'])
        response = api_client.get(reverse('orders:restaurant-order-list'))
        assert len(response.data['data']) == 0

        # 2. Restaurant owner confirms the order
        api_client.force_authenticate(user=users['owner'])
        status_url = reverse('orders:restaurant-order-status', kwargs={'pk': order_id})
        response = api_client.patch(status_url, {'status': 'confirmed'}, format='json')
        assert response.status_code == 200
        assert response.data['data']['status'] == 'confirmed'

        # Transition to preparing then ready
        api_client.patch(status_url, {'status': 'preparing'}, format='json')
        api_client.patch(status_url, {'status': 'ready'}, format='json')

        # 3. Driver views available ready orders
        api_client.force_authenticate(user=users['driver'])
        response = api_client.get(reverse('orders:driver-order-available-list'))
        assert response.status_code == 200
        assert len(response.data['data']) == 1

        # 4. Driver accepts the order
        accept_url = reverse('orders:driver-order-accept', kwargs={'pk': order_id})
        response = api_client.post(accept_url)
        assert response.status_code == 200
        assert response.data['data']['driver'] == driver_profile.id

        # 5. Driver updates status to picked_up
        driver_status_url = reverse('orders:driver-order-status', kwargs={'pk': order_id})
        response = api_client.patch(driver_status_url, {'status': 'picked_up'}, format='json')
        assert response.status_code == 200
        assert response.data['data']['status'] == 'picked_up'
