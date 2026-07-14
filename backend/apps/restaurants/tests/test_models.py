import pytest
from datetime import time
from django.contrib.auth import get_user_model

from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem, MenuItemOption

User = get_user_model()


@pytest.fixture
def restaurant_user(db):
    """Create and return a user with restaurant role."""
    return User.objects.create_user(
        username='restowner',
        email='rest@test.com',
        password='Password123!',
        phone='+1111111111',
        role='restaurant'
    )


@pytest.mark.django_db
class TestRestaurantModels:
    """Test suite for restaurant-related database models."""

    def test_create_restaurant_profile(self, restaurant_user):
        profile = RestaurantProfile.objects.create(
            user=restaurant_user,
            name="Sizzling Pizza",
            location="SRID=4326;POINT (32.49 37.87)",
            address="123 Pizza St",
            cuisine_types=["Pizza", "Italian"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )
        assert profile.name == "Sizzling Pizza"
        assert float(profile.avg_rating) == 0.0
        assert profile.is_active is True
        assert profile.created_at is not None
        assert profile.updated_at is not None
        assert str(profile) == "Sizzling Pizza"

    def test_create_menu_category(self, restaurant_user):
        profile = RestaurantProfile.objects.create(
            user=restaurant_user,
            name="Sizzling Pizza",
            location="SRID=4326;POINT (32.49 37.87)",
            address="123 Pizza St",
            cuisine_types=["Pizza"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )
        category = MenuCategory.objects.create(
            restaurant=profile,
            name="Pizzas",
            sort_order=1
        )
        assert category.name == "Pizzas"
        assert category.sort_order == 1
        assert str(category) == "Sizzling Pizza - Pizzas"

    def test_create_menu_item(self, restaurant_user):
        profile = RestaurantProfile.objects.create(
            user=restaurant_user,
            name="Sizzling Pizza",
            location="SRID=4326;POINT (32.49 37.87)",
            address="123 Pizza St",
            cuisine_types=["Pizza"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )
        category = MenuCategory.objects.create(
            restaurant=profile,
            name="Pizzas"
        )
        item = MenuItem.objects.create(
            restaurant=profile,
            category=category,
            name="Margherita",
            description="Classic tomato and mozzarella",
            price=9.99,
            prep_minutes=12
        )
        assert item.name == "Margherita"
        assert float(item.price) == 9.99
        assert item.is_available is True
        assert item.prep_minutes == 12

    def test_create_menu_item_option(self, restaurant_user):
        profile = RestaurantProfile.objects.create(
            user=restaurant_user,
            name="Sizzling Pizza",
            location="SRID=4326;POINT (32.49 37.87)",
            address="123 Pizza St",
            cuisine_types=["Pizza"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )
        category = MenuCategory.objects.create(
            restaurant=profile,
            name="Pizzas"
        )
        item = MenuItem.objects.create(
            restaurant=profile,
            category=category,
            name="Margherita",
            description="Classic tomato and mozzarella",
            price=9.99
        )
        option = MenuItemOption.objects.create(
            item=item,
            name="Size",
            choices=[{'label': 'Large', 'extra_price': 3.00}]
        )
        assert option.name == "Size"
        assert option.choices[0]['label'] == "Large"
        assert float(option.choices[0]['extra_price']) == 3.00
