import pytest
from datetime import time
from django.contrib.auth import get_user_model

from apps.restaurants.models import RestaurantProfile
from apps.restaurants.services import get_restaurants_in_proximity

User = get_user_model()


@pytest.fixture
def users(db):
    user1 = User.objects.create_user(username='o1', phone='+101', role='restaurant')
    user2 = User.objects.create_user(username='o2', phone='+102', role='restaurant')
    user3 = User.objects.create_user(username='o3', phone='+103', role='restaurant')
    return [user1, user2, user3]


@pytest.mark.django_db
class TestRestaurantProximitySearch:
    """Test suite for proximity-based restaurant search (services.py)."""

    def test_proximity_filtering_and_ordering(self, users):
        # Center coordinates: lat=37.87, lng=32.49
        
        # A: Exactly at center (0 km)
        profile_a = RestaurantProfile.objects.create(
            user=users[0],
            name="Rest A",
            location="SRID=4326;POINT (32.49 37.87)",
            address="Center",
            cuisine_types=["Pizza"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )
        
        # B: ~4.1 km away
        profile_b = RestaurantProfile.objects.create(
            user=users[1],
            name="Rest B",
            location="SRID=4326;POINT (32.525 37.895)",
            address="Near",
            cuisine_types=["Burger"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )

        # C: ~23 km away
        profile_c = RestaurantProfile.objects.create(
            user=users[2],
            name="Rest C",
            location="SRID=4326;POINT (32.70 38.00)",
            address="Far",
            cuisine_types=["Kebab"],
            opens_at=time(9, 0),
            closes_at=time(22, 0)
        )

        # Test radius=5km: Should return A and B
        near_results = list(get_restaurants_in_proximity(lat=37.87, lng=32.49, radius_km=5.0))
        assert len(near_results) == 2
        assert near_results[0].id == profile_a.id
        assert near_results[1].id == profile_b.id

        # Test radius=25km: Should return all three ordered by distance
        far_results = list(get_restaurants_in_proximity(lat=37.87, lng=32.49, radius_km=25.0))
        assert len(far_results) == 3
        assert far_results[0].id == profile_a.id
        assert far_results[1].id == profile_b.id
        assert far_results[2].id == profile_c.id
