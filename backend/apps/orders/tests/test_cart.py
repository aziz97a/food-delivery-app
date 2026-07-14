import pytest
from decimal import Decimal
from datetime import time
from django.contrib.auth import get_user_model

from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem, MenuItemOption
from apps.orders.cart import CartService, CartRestaurantMismatch

User = get_user_model()


@pytest.fixture
def users(db):
    c1 = User.objects.create_user(username='cust1', phone='+1991', role='customer')
    o1 = User.objects.create_user(username='own1', phone='+1992', role='restaurant')
    o2 = User.objects.create_user(username='own2', phone='+1993', role='restaurant')
    return {'customer': c1, 'owner1': o1, 'owner2': o2}


@pytest.fixture
def restaurant1(db, users):
    return RestaurantProfile.objects.create(
        user=users['owner1'],
        name="Pizza Shack",
        location="SRID=4326;POINT (32.49 37.87)",
        address="123 Palace Rd",
        cuisine_types=["Pizza"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.fixture
def restaurant2(db, users):
    return RestaurantProfile.objects.create(
        user=users['owner2'],
        name="Burger Joint",
        location="SRID=4326;POINT (32.50 37.88)",
        address="456 Palace Rd",
        cuisine_types=["Burgers"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.fixture
def items(db, restaurant1, restaurant2):
    cat1 = MenuCategory.objects.create(restaurant=restaurant1, name="Pizzas")
    cat2 = MenuCategory.objects.create(restaurant=restaurant2, name="Burgers")
    
    item1 = MenuItem.objects.create(
        restaurant=restaurant1,
        category=cat1,
        name="Margherita",
        description="Tomato & cheese",
        price=10.00
    )
    item2 = MenuItem.objects.create(
        restaurant=restaurant2,
        category=cat2,
        name="Classic Burger",
        description="Beef patty",
        price=8.00
    )
    return {'pizza': item1, 'burger': item2}


@pytest.mark.django_db
class TestCartService:
    """Test suite for Redis-based CartService."""

    def test_add_and_get_item(self, users, items):
        service = CartService()
        user_id = users['customer'].id
        service.clear(user_id)

        # Add item
        cart = service.add_item(user_id, items['pizza'].id, quantity=2)
        assert cart['restaurant_id'] == items['pizza'].restaurant.id
        assert len(cart['items']) == 1

        # Retrieve cart
        fetched = service.get_cart(user_id)
        assert fetched['restaurant_id'] == items['pizza'].restaurant.id
        cart_item = list(fetched['items'].values())[0]
        assert cart_item['menu_item_id'] == items['pizza'].id
        assert cart_item['quantity'] == 2

    def test_cart_restaurant_mismatch(self, users, items):
        service = CartService()
        user_id = users['customer'].id
        service.clear(user_id)

        # Add Pizza Shack item
        service.add_item(user_id, items['pizza'].id)

        # Attempt to add Burger Joint item (mismatch)
        with pytest.raises(CartRestaurantMismatch):
            service.add_item(user_id, items['burger'].id)

    def test_update_and_remove_item(self, users, items):
        service = CartService()
        user_id = users['customer'].id
        service.clear(user_id)

        service.add_item(user_id, items['pizza'].id, quantity=1)
        cart = service.get_cart(user_id)
        cart_item_id = list(cart['items'].keys())[0]

        # Update quantity
        cart = service.update_item(user_id, cart_item_id, quantity=5)
        assert cart['items'][cart_item_id]['quantity'] == 5

        # Remove item
        cart = service.remove_item(user_id, cart_item_id)
        assert len(cart['items']) == 0
        assert cart['restaurant_id'] is None

    def test_calculate_subtotal_with_options(self, users, items):
        service = CartService()
        user_id = users['customer'].id
        service.clear(user_id)

        MenuItemOption.objects.create(
            item=items['pizza'], name='Size',
            choices=[{'label': 'Large', 'extra_price': '3.50'}],
        )
        MenuItemOption.objects.create(
            item=items['pizza'], name='Extra Cheese',
            choices=[{'label': 'Yes', 'extra_price': '1.00'}],
        )

        # The request price is intentionally wrong; CartService must use the
        # menu's server-side option prices.
        options = [
            {'name': 'Size', 'choice': {'label': 'Large', 'extra_price': -999}},
            {'name': 'Extra Cheese', 'choice': {'label': 'Yes', 'extra_price': -999}}
        ]
        service.add_item(user_id, items['pizza'].id, quantity=2, options=options)

        # Subtotal should be (10.00 + 3.50 + 1.00) * 2 = 29.00
        subtotal = service.calculate_subtotal(user_id)
        assert subtotal == Decimal('29.00')

    def test_rejects_unknown_option_choice(self, users, items):
        MenuItemOption.objects.create(
            item=items['pizza'], name='Size',
            choices=[{'label': 'Large', 'extra_price': '3.50'}],
        )
        with pytest.raises(ValueError, match='Invalid option selection'):
            CartService().add_item(
                users['customer'].id,
                items['pizza'].id,
                options=[{'name': 'Size', 'choice': {'label': 'Free', 'extra_price': '-100'}}],
            )
