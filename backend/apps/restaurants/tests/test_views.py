import pytest
from datetime import time
from django.urls import reverse
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def restaurant_user(db):
    return User.objects.create_user(
        username='restaurant_owner',
        email='owner@test.com',
        password='SecurePass123!',
        phone='+1234567890',
        role='restaurant'
    )


@pytest.fixture
def other_restaurant_user(db):
    return User.objects.create_user(
        username='other_owner',
        email='other@test.com',
        password='SecurePass123!',
        phone='+1234567899',
        role='restaurant'
    )


@pytest.fixture
def customer_user(db):
    return User.objects.create_user(
        username='customer_user',
        email='customer@test.com',
        password='SecurePass123!',
        phone='+10987654321',
        role='customer'
    )


@pytest.fixture
def restaurant_profile(db, restaurant_user):
    return RestaurantProfile.objects.create(
        user=restaurant_user,
        name="Pizza Palace",
        name_en="Pizza Palace",
        name_tr="Pizza Sarayi",
        name_ar="قصر البيتزا",
        description="Best pizzas in town",
        description_en="Best pizzas in town",
        description_tr="Sehirdeki en iyi pizzalar",
        description_ar="أفضل بيتزا في المدينة",
        location="SRID=4326;POINT (32.49 37.87)",
        address="123 Palace Rd",
        address_en="123 Palace Rd",
        address_tr="123 Saray Caddesi",
        address_ar="123 طريق القصر",
        cuisine_types=["Pizza", "Italian"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.mark.django_db
class TestRestaurantViews:
    """Integration tests for restaurant profile, menu listing, and translation views."""

    def test_list_restaurants_unauthenticated(self, api_client, restaurant_profile):
        url = reverse('restaurants:restaurant-list')
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert len(response.data['data']) == 1
        assert response.data['data'][0]['name'] == 'Pizza Palace'

    def test_list_restaurants_with_geo_filters(self, api_client, restaurant_profile):
        url = reverse('restaurants:restaurant-list')
        # In proximity (radius=5km)
        response = api_client.get(url, {'lat': 37.87, 'lng': 32.49, 'radius': 5})
        assert response.status_code == 200
        assert len(response.data['data']) == 1

        # Out of proximity (radius=1km) at a distant point
        response = api_client.get(url, {'lat': 38.00, 'lng': 32.70, 'radius': 1})
        assert response.status_code == 200
        assert len(response.data['data']) == 0

    def test_list_restaurants_with_cuisine_and_search_filters(self, api_client, restaurant_profile):
        url = reverse('restaurants:restaurant-list')
        
        # Test cuisine filter match
        response = api_client.get(url, {'cuisine': 'Pizza'})
        assert len(response.data['data']) == 1

        # Test cuisine filter mismatch
        response = api_client.get(url, {'cuisine': 'Sushi'})
        assert len(response.data['data']) == 0

        # Test text search match
        response = api_client.get(url, {'search': 'Palace'})
        assert len(response.data['data']) == 1

        # Test text search mismatch
        response = api_client.get(url, {'search': 'Burger'})
        assert len(response.data['data']) == 0

    def test_get_restaurant_detail(self, api_client, restaurant_profile):
        url = reverse('restaurants:restaurant-detail', kwargs={'pk': restaurant_profile.pk})
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data['data']['name'] == 'Pizza Palace'

    def test_get_restaurant_me_permissions(self, api_client, customer_user, restaurant_user):
        url = reverse('restaurants:restaurant-me')
        
        # Unauthenticated -> 401
        response = api_client.get(url)
        assert response.status_code == 401

        # Customer role -> 403
        api_client.force_authenticate(user=customer_user)
        response = api_client.get(url)
        assert response.status_code == 403

        # Restaurant owner (with no profile created yet) -> 404
        api_client.force_authenticate(user=restaurant_user)
        response = api_client.get(url)
        assert response.status_code == 404

    def test_update_restaurant_me(self, api_client, restaurant_user):
        url = reverse('restaurants:restaurant-me')
        api_client.force_authenticate(user=restaurant_user)

        data = {
            'name': 'Updated Pizza Palace',
            'location': {'lat': 37.88, 'lng': 32.50},
            'address': '456 Updated St',
            'cuisine_types': ['Pizza', 'Wings'],
            'opens_at': '10:00:00',
            'closes_at': '23:00:00'
        }

        # Create/Update profile via PUT
        response = api_client.put(url, data, format='json')
        assert response.status_code == 200
        assert response.data['data']['name'] == 'Updated Pizza Palace'
        assert response.data['data']['location']['lat'] == 37.88
        assert response.data['data']['location']['lng'] == 32.50
        assert response.data['data']['cuisine_types'] == ['Pizza', 'Wings']


@pytest.mark.django_db
class TestMenuViews:
    """Integration tests for Menu category and menu item CRUD endpoints."""

    def test_category_crud_permissions_and_ownership(self, api_client, restaurant_user, other_restaurant_user, restaurant_profile):
        # 1. Create category
        api_client.force_authenticate(user=restaurant_user)
        create_url = reverse('restaurants:category-list-create')
        response = api_client.post(create_url, {'name': 'Desserts', 'sort_order': 2})
        assert response.status_code == 201
        category_id = response.data['data']['id']
        assert response.data['data']['name'] == 'Desserts'

        # 2. Patch category by other restaurant owner -> 403 Forbidden
        api_client.force_authenticate(user=other_restaurant_user)
        detail_url = reverse('restaurants:category-detail', kwargs={'pk': category_id})
        response = api_client.patch(detail_url, {'name': 'Cheeky Desserts'})
        assert response.status_code == 403

        # 3. Patch category by owner -> 200 OK
        api_client.force_authenticate(user=restaurant_user)
        response = api_client.patch(detail_url, {'name': 'Super Desserts'})
        assert response.status_code == 200
        assert response.data['data']['name'] == 'Super Desserts'

        # 4. Delete category by owner -> 200 OK
        response = api_client.delete(detail_url)
        assert response.status_code == 200
        assert not MenuCategory.objects.filter(id=category_id).exists()

    def test_menu_item_crud_with_nested_options(self, api_client, restaurant_user, restaurant_profile):
        api_client.force_authenticate(user=restaurant_user)
        
        # Create category first
        category = MenuCategory.objects.create(restaurant=restaurant_profile, name="Sides")

        # Create item with nested options
        create_url = reverse('restaurants:item-list-create')
        item_data = {
            'category': category.id,
            'name': 'Garlic Bread',
            'description': 'Garlic bread with cheese',
            'price': 4.50,
            'prep_minutes': 8,
            'options': [
                {
                    'name': 'Extra Cheese',
                    'choices': [{'label': 'Yes', 'extra_price': 1.00}, {'label': 'No', 'extra_price': 0.00}]
                }
            ]
        }
        response = api_client.post(create_url, item_data, format='json')
        assert response.status_code == 201
        item_id = response.data['data']['id']
        assert response.data['data']['name'] == 'Garlic Bread'
        
        # Verify options are created
        item = MenuItem.objects.get(id=item_id)
        assert item.options.count() == 1
        assert item.options.first().name == 'Extra Cheese'

        # Update item options
        detail_url = reverse('restaurants:item-detail', kwargs={'pk': item_id})
        updated_data = {
            'price': 4.99,
            'options': [
                {
                    'name': 'Toppings',
                    'choices': [{'label': 'Jalapenos', 'extra_price': 0.50}]
                }
            ]
        }
        response = api_client.patch(detail_url, updated_data, format='json')
        assert response.status_code == 200
        assert float(response.data['data']['price']) == 4.99
        assert len(response.data['data']['options']) == 1
        assert response.data['data']['options'][0]['name'] == 'Toppings'


@pytest.mark.django_db
class TestAcceptLanguageTranslations:
    """Integration tests for Accept-Language header translations."""

    def test_restaurant_translation_by_header(self, api_client, restaurant_profile):
        url = reverse('restaurants:restaurant-detail', kwargs={'pk': restaurant_profile.pk})

        # 1. Turkish translation
        response = api_client.get(url, HTTP_ACCEPT_LANGUAGE='tr')
        assert response.status_code == 200
        assert response.data['data']['name'] == 'Pizza Sarayi'
        assert response.data['data']['description'] == 'Sehirdeki en iyi pizzalar'
        assert response.data['data']['address'] == '123 Saray Caddesi'

        # 2. Arabic translation
        response = api_client.get(url, HTTP_ACCEPT_LANGUAGE='ar')
        assert response.status_code == 200
        assert response.data['data']['name'] == 'قصر البيتزا'
        assert response.data['data']['description'] == 'أفضل بيتزا في المدينة'
        assert response.data['data']['address'] == '123 طريق القصر'

        # 3. Default English translation
        response = api_client.get(url, HTTP_ACCEPT_LANGUAGE='en')
        assert response.status_code == 200
        assert response.data['data']['name'] == 'Pizza Palace'
        assert response.data['data']['description'] == 'Best pizzas in town'
        assert response.data['data']['address'] == '123 Palace Rd'

    def test_menu_item_translations_view(self, api_client, restaurant_user, restaurant_profile):
        api_client.force_authenticate(user=restaurant_user)
        category = MenuCategory.objects.create(restaurant=restaurant_profile, name="Desserts")
        item = MenuItem.objects.create(
            restaurant=restaurant_profile,
            category=category,
            name="Cake",
            name_en="Cake",
            name_tr="Pasta",
            name_ar="كعكة",
            description="Chocolate cake",
            description_en="Chocolate cake",
            description_tr="Cikolatali pasta",
            description_ar="كعكة الشوكولاتة",
            price=3.99
        )
        url = reverse('restaurants:item-translations', kwargs={'pk': item.pk})
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data['data']['name']['en'] == "Cake"
        assert response.data['data']['name']['tr'] == "Pasta"
        assert response.data['data']['name']['ar'] == "كعكة"
        assert response.data['data']['description']['en'] == "Chocolate cake"

    def test_restaurant_translation_status_view(self, api_client, restaurant_user, restaurant_profile):
        api_client.force_authenticate(user=restaurant_user)
        url = reverse('restaurants:translation-status')
        response = api_client.get(url)
        assert response.status_code == 200
        # Percentage should be 100% since only profile exists and all its tr/ar/en values are set
        assert response.data['data']['completeness_percentage'] == 100.0

