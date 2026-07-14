import pytest
from decimal import Decimal
from datetime import time, timedelta
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from django.core.exceptions import ValidationError

from common.fields import Point
from apps.restaurants.models import RestaurantProfile, MenuCategory, MenuItem
from apps.orders.models import Order
from apps.orders.services import create_order
from apps.orders.cart import CartService
from apps.promotions.models import Coupon, CouponUsage, RestaurantOffer
from apps.promotions.services import validate_coupon, apply_coupon

User = get_user_model()


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def users(db):
    c1 = User.objects.create_user(username='cust1', phone='+1991', password='Password123!', role='customer', is_verified=True)
    c2 = User.objects.create_user(username='cust2', phone='+1992', password='Password123!', role='customer', is_verified=True)
    o1 = User.objects.create_user(username='own1', phone='+1993', password='Password123!', role='restaurant')
    o2 = User.objects.create_user(username='own2', phone='+1994', password='Password123!', role='restaurant')
    admin = User.objects.create_superuser(username='admin', phone='+1995', password='Password123!', email='admin@test.com')
    return {
        'customer': c1,
        'customer2': c2,
        'owner': o1,
        'owner2': o2,
        'admin': admin
    }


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
        user=users['owner2'],
        name="Burger Joint",
        location="SRID=4326;POINT (32.50 37.88)",
        address="456 Hill Rd",
        cuisine_types=["Burgers"],
        opens_at=time(9, 0),
        closes_at=time(22, 0)
    )


@pytest.fixture
def menu_item(db, restaurant_profile):
    cat = MenuCategory.objects.create(restaurant=restaurant_profile, name="Pizzas")
    return MenuItem.objects.create(
        restaurant=restaurant_profile,
        category=cat,
        name="Margherita",
        description="Tomato & cheese",
        price=10.00
    )


@pytest.fixture
def other_menu_item(db, other_restaurant_profile):
    cat = MenuCategory.objects.create(restaurant=other_restaurant_profile, name="Burgers")
    return MenuItem.objects.create(
        restaurant=other_restaurant_profile,
        category=cat,
        name="Cheeseburger",
        description="Beef & cheese",
        price=8.00
    )


@pytest.mark.django_db
class TestCouponValidationService:
    """Direct tests for validation and calculation services."""

    def test_coupon_not_found(self, users):
        coupon, err = validate_coupon("NONEXISTENT", users['customer'], {'subtotal': 20.00, 'restaurant': None})
        assert coupon is None
        assert err == 'COUPON_NOT_FOUND'

    def test_coupon_inactive(self, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="INACTIVE",
            discount_type="percentage",
            discount_value=10.00,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=False,
            created_by=users['admin']
        )
        c, err = validate_coupon("INACTIVE", users['customer'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is None
        assert err == 'COUPON_INACTIVE'

    def test_coupon_expired(self, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="EXPIRED",
            discount_type="percentage",
            discount_value=10.00,
            valid_from=timezone.now() - timedelta(days=5),
            valid_until=timezone.now() - timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        c, err = validate_coupon("EXPIRED", users['customer'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is None
        assert err == 'COUPON_EXPIRED'

    def test_coupon_usage_exhausted(self, users, restaurant_profile, menu_item):
        coupon = Coupon.objects.create(
            code="EXHAUSTED",
            discount_type="fixed",
            discount_value=5.00,
            usage_limit=1,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        # Create an order using it
        order = Order.objects.create(
            customer=users['customer'],
            restaurant=restaurant_profile,
            delivery_address="Test",
            delivery_location="SRID=4326;POINT (32.49 37.87)",
            subtotal=20.00,
            delivery_fee=2.50,
            total=22.50
        )
        CouponUsage.objects.create(coupon=coupon, user=users['customer'], order=order, discount_applied=5.00)

        # Validate again
        c, err = validate_coupon("EXHAUSTED", users['customer2'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is None
        assert err == 'COUPON_USAGE_EXHAUSTED'

    def test_coupon_user_limit_reached(self, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="USERLIMIT",
            discount_type="fixed",
            discount_value=5.00,
            per_user_limit=1,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        order = Order.objects.create(
            customer=users['customer'],
            restaurant=restaurant_profile,
            delivery_address="Test",
            delivery_location="SRID=4326;POINT (32.49 37.87)",
            subtotal=20.00,
            delivery_fee=2.50,
            total=22.50
        )
        CouponUsage.objects.create(coupon=coupon, user=users['customer'], order=order, discount_applied=5.00)

        # Same user gets error
        c, err = validate_coupon("USERLIMIT", users['customer'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is None
        assert err == 'COUPON_USER_LIMIT_REACHED'

        # Different user is fine
        c, err = validate_coupon("USERLIMIT", users['customer2'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is not None
        assert err is None

    def test_coupon_min_order_not_met(self, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="MINORDER",
            discount_type="fixed",
            discount_value=5.00,
            min_order_value=15.00,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        c, err = validate_coupon("MINORDER", users['customer'], {'subtotal': 10.00, 'restaurant': restaurant_profile})
        assert c is None
        assert err == 'COUPON_MIN_ORDER_NOT_MET'

    def test_coupon_wrong_restaurant(self, users, restaurant_profile, other_restaurant_profile):
        coupon = Coupon.objects.create(
            code="WRONGREST",
            discount_type="fixed",
            discount_value=5.00,
            restaurant=restaurant_profile,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        c, err = validate_coupon("WRONGREST", users['customer'], {'subtotal': 20.00, 'restaurant': other_restaurant_profile})
        assert c is None
        assert err == 'COUPON_WRONG_RESTAURANT'

    def test_coupon_first_order_only(self, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="FIRSTORDER",
            discount_type="fixed",
            discount_value=5.00,
            first_order_only=True,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        # Customer2 has no orders -> valid
        c, err = validate_coupon("FIRSTORDER", users['customer2'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is not None
        assert err is None

        # Create prior order for customer
        Order.objects.create(
            customer=users['customer'],
            restaurant=restaurant_profile,
            delivery_address="Test",
            delivery_location="SRID=4326;POINT (32.49 37.87)",
            subtotal=20.00,
            delivery_fee=2.50,
            total=22.50
        )
        # Customer has order now -> invalid
        c, err = validate_coupon("FIRSTORDER", users['customer'], {'subtotal': 20.00, 'restaurant': restaurant_profile})
        assert c is None
        assert err == 'COUPON_FIRST_ORDER_ONLY'


@pytest.mark.django_db
class TestCouponApplicationService:
    """Test coupon application logic and pricing adjustments."""

    def test_apply_percentage(self, users):
        coupon = Coupon(discount_type='percentage', discount_value=20.00)
        res = apply_coupon(coupon, Decimal('50.00'), Decimal('2.50'))
        assert res['discount'] == Decimal('10.00')
        assert res['new_total'] == Decimal('42.50')

    def test_apply_percentage_cap(self, users):
        coupon = Coupon(discount_type='percentage', discount_value=20.00, max_discount_cap=5.00)
        res = apply_coupon(coupon, Decimal('50.00'), Decimal('2.50'))
        assert res['discount'] == Decimal('5.00')
        assert res['new_total'] == Decimal('47.50')

    def test_apply_fixed(self, users):
        coupon = Coupon(discount_type='fixed', discount_value=15.00)
        res = apply_coupon(coupon, Decimal('50.00'), Decimal('2.50'))
        assert res['discount'] == Decimal('15.00')
        assert res['new_total'] == Decimal('37.50')

    def test_apply_fixed_limit(self, users):
        # Discount cannot exceed subtotal
        coupon = Coupon(discount_type='fixed', discount_value=60.00)
        res = apply_coupon(coupon, Decimal('50.00'), Decimal('2.50'))
        assert res['discount'] == Decimal('50.00')
        assert res['new_total'] == Decimal('2.50')

    def test_apply_free_delivery(self, users):
        coupon = Coupon(discount_type='free_delivery', discount_value=0.00)
        res = apply_coupon(coupon, Decimal('50.00'), Decimal('2.50'))
        assert res['discount'] == Decimal('2.50')
        assert res['delivery_fee'] == Decimal('0.00')
        assert res['new_total'] == Decimal('50.00')


@pytest.mark.django_db
class TestOrderCheckoutIntegration:
    """Test checkout integration with coupons."""

    def test_checkout_with_valid_coupon(self, users, restaurant_profile, menu_item):
        coupon = Coupon.objects.create(
            code="SAVE10",
            discount_type="fixed",
            discount_value=10.00,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        cart_service = CartService()
        cart_service.clear(users['customer'].id)
        cart_service.add_item(users['customer'].id, menu_item.id, quantity=3) # Subtotal: $30

        order = create_order(
            customer=users['customer'],
            delivery_address="456 Palace Rd",
            delivery_location=Point(32.491, 37.871),
            coupon_code="SAVE10"
        )
        assert order.coupon == coupon
        assert order.discount_amount == Decimal('10.00')
        assert order.subtotal == Decimal('30.00')
        # Delivery fee is calculated as $2.61, total should be subtotal ($30) + delivery ($2.61) - discount ($10) = $22.61
        assert order.total == Decimal('22.61')

        # Verify CouponUsage was recorded
        assert CouponUsage.objects.filter(coupon=coupon, user=users['customer'], order=order).exists()

    def test_checkout_with_invalid_coupon_raises(self, users, restaurant_profile, menu_item):
        coupon = Coupon.objects.create(
            code="EXPIRED",
            discount_type="fixed",
            discount_value=10.00,
            valid_from=timezone.now() - timedelta(days=5),
            valid_until=timezone.now() - timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        cart_service = CartService()
        cart_service.clear(users['customer'].id)
        cart_service.add_item(users['customer'].id, menu_item.id, quantity=3)

        with pytest.raises(ValidationError) as exc_info:
            create_order(
                customer=users['customer'],
                delivery_address="456 Palace Rd",
                delivery_location=Point(32.491, 37.871),
                coupon_code="EXPIRED"
            )
        assert 'coupon' in exc_info.value.message_dict
        assert exc_info.value.message_dict['coupon'][0] == 'COUPON_EXPIRED'


@pytest.mark.django_db
class TestPromotionsAPI:
    """Integration tests for the promotions REST endpoints."""

    def test_validate_coupon_endpoint(self, api_client, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="SUMMER20",
            discount_type="percentage",
            discount_value=20.00,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        api_client.force_authenticate(user=users['customer'])
        validate_url = reverse('promotions:coupon-validate')

        # Post data
        post_data = {
            'code': 'SUMMER20',
            'restaurant_id': restaurant_profile.id,
            'subtotal': '50.00'
        }
        response = api_client.post(validate_url, post_data, format='json')
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert response.data['data']['valid'] is True
        assert response.data['data']['discount'] == '10.00'
        assert response.data['data']['new_total'] == '40.00'

    def test_validate_coupon_endpoint_invalid(self, api_client, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="EXPIRED",
            discount_type="percentage",
            discount_value=20.00,
            valid_from=timezone.now() - timedelta(days=5),
            valid_until=timezone.now() - timedelta(days=1),
            is_active=True,
            created_by=users['admin']
        )
        api_client.force_authenticate(user=users['customer'])
        validate_url = reverse('promotions:coupon-validate')

        post_data = {
            'code': 'EXPIRED',
            'restaurant_id': restaurant_profile.id,
            'subtotal': '50.00'
        }
        response = api_client.post(validate_url, post_data, format='json')
        assert response.status_code == 400
        assert response.data['status'] == 'error'
        assert response.data['code'] == 'COUPON_EXPIRED'

    def test_admin_create_coupon(self, api_client, users):
        api_client.force_authenticate(user=users['admin'])
        create_url = reverse('promotions:admin-coupon-create')

        post_data = {
            'code': 'PLATFORM15',
            'discount_type': 'percentage',
            'discount_value': '15.00',
            'valid_from': timezone.now().isoformat(),
            'valid_until': (timezone.now() + timedelta(days=5)).isoformat()
        }
        response = api_client.post(create_url, post_data, format='json')
        assert response.status_code == 201
        assert response.data['status'] == 'success'
        assert response.data['data']['code'] == 'PLATFORM15'

        # Non-admin cannot create
        api_client.force_authenticate(user=users['customer'])
        response = api_client.post(create_url, post_data, format='json')
        assert response.status_code == 403

    def test_restaurant_coupon_list_create(self, api_client, users, restaurant_profile):
        api_client.force_authenticate(user=users['owner'])
        url = reverse('promotions:restaurant-coupon-list-create')

        # Create restaurant coupon
        post_data = {
            'code': 'SHACK10',
            'discount_type': 'fixed',
            'discount_value': '10.00',
            'valid_from': timezone.now().isoformat(),
            'valid_until': (timezone.now() + timedelta(days=5)).isoformat(),
        }
        response = api_client.post(url, post_data, format='json')
        assert response.status_code == 201
        assert response.data['status'] == 'success'
        assert response.data['data']['code'] == 'SHACK10'
        assert response.data['data']['restaurant'] == restaurant_profile.id

        # List coupons
        response = api_client.get(url)
        assert response.status_code == 200
        assert len(response.data['data']) == 1
        assert response.data['data'][0]['code'] == 'SHACK10'

    def test_restaurant_modify_deactivate_coupon(self, api_client, users, restaurant_profile):
        coupon = Coupon.objects.create(
            code="SHACK20",
            discount_type="fixed",
            discount_value=20.00,
            restaurant=restaurant_profile,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['owner']
        )
        api_client.force_authenticate(user=users['owner'])
        detail_url = reverse('promotions:restaurant-coupon-detail', kwargs={'pk': coupon.id})

        response = api_client.patch(detail_url, {'is_active': False}, format='json')
        assert response.status_code == 200
        assert response.data['data']['is_active'] is False

    def test_restaurant_cannot_modify_other_restaurant_coupon(self, api_client, users, restaurant_profile, other_restaurant_profile):
        coupon = Coupon.objects.create(
            code="SHACK20",
            discount_type="fixed",
            discount_value=20.00,
            restaurant=restaurant_profile,
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=1),
            is_active=True,
            created_by=users['owner']
        )
        # Owner2 is logged in
        api_client.force_authenticate(user=users['owner2'])
        detail_url = reverse('promotions:restaurant-coupon-detail', kwargs={'pk': coupon.id})

        response = api_client.patch(detail_url, {'is_active': False}, format='json')
        assert response.status_code == 403

    def test_restaurant_offer_public_list(self, api_client, users, restaurant_profile):
        offer = RestaurantOffer.objects.create(
            restaurant=restaurant_profile,
            offer_type='bogo',
            title='Buy 1 Get 1 Free',
            description='Buy one Margherita get one free',
            config={'buy_qty': 1, 'get_qty': 1},
            valid_from=timezone.now() - timedelta(days=1),
            valid_until=timezone.now() + timedelta(days=5),
            is_active=True
        )
        # Public call (no auth)
        url = reverse('promotions:restaurant-offers-public-list', kwargs={'id': restaurant_profile.id})
        response = api_client.get(url)
        assert response.status_code == 200
        assert len(response.data['data']) == 1
        assert response.data['data'][0]['title'] == 'Buy 1 Get 1 Free'

    def test_admin_promotions_stats(self, api_client, users):
        api_client.force_authenticate(user=users['admin'])
        url = reverse('promotions:admin-promotions-stats')
        response = api_client.get(url)
        assert response.status_code == 200
        assert response.data['status'] == 'success'
        assert 'total_coupons' in response.data['data']
