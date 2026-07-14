import pytest
from decimal import Decimal
from datetime import time
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError

from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem, MenuItemOption
from apps.drivers.models import DriverProfile
from apps.orders.cart import CartService
from apps.orders.models import Order, OrderItem
from apps.orders.services import create_order, transition_order, calculate_delivery_fee

User = get_user_model()


@pytest.fixture
def users(db):
    c1 = User.objects.create_user(username='cust1', phone='+1991', role='customer', is_verified=True)
    o1 = User.objects.create_user(username='own1', phone='+1992', role='restaurant')
    d1 = User.objects.create_user(username='driv1', phone='+1993', role='driver')
    d2 = User.objects.create_user(username='driv2', phone='+1994', role='driver')
    return {'customer': c1, 'owner': o1, 'driver1': d1, 'driver2': d2}


@pytest.fixture
def restaurant(db, users):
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
def driver_profile(db, users):
    return DriverProfile.objects.create(
        user=users['driver1'],
        vehicle_type='bike',
        license_plate='XYZ-123',
        is_available=True,
        current_location="SRID=4326;POINT (32.491 37.871)"
    )


@pytest.fixture
def other_driver_profile(db, users):
    return DriverProfile.objects.create(
        user=users['driver2'],
        vehicle_type='car',
        license_plate='ABC-456',
        is_available=True,
        current_location="SRID=4326;POINT (32.50 37.88)"
    )


@pytest.fixture
def item(db, restaurant):
    cat = MenuCategory.objects.create(restaurant=restaurant, name="Pizzas")
    return MenuItem.objects.create(
        restaurant=restaurant,
        category=cat,
        name="Margherita",
        description="Tomato & cheese",
        price=10.00
    )


@pytest.mark.django_db
class TestOrderServices:
    """Test suite for order creation, fee calculation, and transition logic."""

    def test_calculate_delivery_fee(self):
        from common.fields import Point
        
        # Test minimum fee cap ($2.50) for identical location (distance = 0)
        loc1 = Point(32.49, 37.87)
        fee = calculate_delivery_fee(loc1, loc1)
        assert fee == Decimal('2.50')

        # Test calculated fee (base $2.50 + distance * $0.75 = $2.61) for close location
        loc2 = Point(32.491, 37.871)
        fee = calculate_delivery_fee(loc1, loc2)
        assert fee == Decimal('2.61')

        # Test maximum fee cap ($15.00) for very distant location
        loc3 = Point(33.50, 39.00)
        fee = calculate_delivery_fee(loc1, loc3)
        assert fee == Decimal('15.00')

    def test_create_order_workflow(self, users, restaurant, item):
        cart_service = CartService()
        user_id = users['customer'].id
        cart_service.clear(user_id)

        MenuItemOption.objects.create(
            item=item,
            name='Extra Cheese',
            choices=[{'label': 'Yes', 'extra_price': '1.50'}],
        )

        # Set up cart with options
        options = [{'name': 'Extra Cheese', 'choice': {'label': 'Yes', 'extra_price': 1.50}}]
        cart_service.add_item(user_id, item.id, quantity=2, options=options)

        from common.fields import Point
        delivery_location = Point(32.491, 37.871)

        # Checkout
        order = create_order(
            customer=users['customer'],
            delivery_address="123 Close St",
            delivery_location=delivery_location
        )

        assert order.status == Order.Status.PENDING
        assert order.subtotal == Decimal('23.00')  # (10 + 1.50) * 2
        assert order.delivery_fee == Decimal('2.61')
        assert order.total == Decimal('25.61')
        
        # Verify OrderItem snapshot price
        order_item = order.items.first()
        assert order_item.unit_price == Decimal('11.50')

        # Verify Redis cart is cleared
        cart = cart_service.get_cart(user_id)
        assert len(cart['items']) == 0

    def test_immutable_price_snapshot(self, users, restaurant, item):
        cart_service = CartService()
        user_id = users['customer'].id
        cart_service.clear(user_id)

        cart_service.add_item(user_id, item.id, quantity=1)

        from common.fields import Point
        order = create_order(
            customer=users['customer'],
            delivery_address="123 Close St",
            delivery_location=Point(32.491, 37.871)
        )
        
        # Modify MenuItem price in database
        item.price = 15.00
        item.save()

        # Retrieve order item price — must remain unchanged at 10.00
        order_item = OrderItem.objects.get(order=order)
        assert order_item.unit_price == Decimal('10.00')

    def test_state_transitions(self, users, restaurant, item, driver_profile, other_driver_profile):
        cart_service = CartService()
        user_id = users['customer'].id
        cart_service.clear(user_id)
        cart_service.add_item(user_id, item.id, quantity=1)

        from common.fields import Point
        order = create_order(
            customer=users['customer'],
            delivery_address="123 Close St",
            delivery_location=Point(32.491, 37.871)
        )

        # 1. Valid flow: pending -> confirmed (restaurant owner actor)
        transition_order(order, Order.Status.CONFIRMED, actor=users['owner'])
        assert order.status == Order.Status.CONFIRMED

        # 2. Invalid flow: confirmed -> delivered (raises ValidationError)
        with pytest.raises(ValidationError):
            transition_order(order, Order.Status.DELIVERED, actor=users['owner'])

        # 3. Valid flow: confirmed -> preparing
        transition_order(order, Order.Status.PREPARING, actor=users['owner'])
        
        # 4. Valid flow: preparing -> ready
        transition_order(order, Order.Status.READY, actor=users['owner'])

        # 5. Assign driver & accept order
        order.driver = driver_profile
        order.save()

        # 6. Driver transitions: ready -> picked_up
        transition_order(order, Order.Status.PICKED_UP, actor=users['driver1'])

        # 7. Unassigned driver tries to mark delivered -> raises ValidationError
        with pytest.raises(ValidationError):
            transition_order(order, Order.Status.DELIVERED, actor=users['driver2'])

        # 8. Assigned driver marks delivered -> valid
        transition_order(order, Order.Status.DELIVERED, actor=users['driver1'])
        assert order.status == Order.Status.DELIVERED
