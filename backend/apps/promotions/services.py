from decimal import Decimal
from django.db import transaction
from django.utils import timezone
from .models import Coupon, CouponUsage


def validate_coupon(code: str, user, cart, *, lock: bool = False) -> tuple[Coupon | None, str | None]:
    """
    Returns (coupon, None) if valid.
    Returns (None, error_code) if invalid.
    Error codes: COUPON_NOT_FOUND, COUPON_EXPIRED, COUPON_INACTIVE,
                 COUPON_USAGE_EXHAUSTED, COUPON_USER_LIMIT_REACHED,
                 COUPON_MIN_ORDER_NOT_MET, COUPON_WRONG_RESTAURANT,
                 COUPON_FIRST_ORDER_ONLY
    """
    if not code:
        return None, 'COUPON_NOT_FOUND'

    try:
        coupons = Coupon.objects
        if lock:
            if not transaction.get_connection().in_atomic_block:
                raise RuntimeError('Coupon validation locking requires an active transaction.')
            coupons = coupons.select_for_update()
        coupon = coupons.get(code__iexact=code.strip())
    except Coupon.DoesNotExist:
        return None, 'COUPON_NOT_FOUND'

    if not coupon.is_active:
        return None, 'COUPON_INACTIVE'

    now = timezone.now()
    if not (coupon.valid_from <= now <= coupon.valid_until):
        return None, 'COUPON_EXPIRED'

    if coupon.usage_limit is not None:
        if coupon.usages.count() >= coupon.usage_limit:
            return None, 'COUPON_USAGE_EXHAUSTED'

    user_uses = coupon.usages.filter(user=user).count()
    if user_uses >= coupon.per_user_limit:
        return None, 'COUPON_USER_LIMIT_REACHED'

    # Retrieve subtotal from cart (duck-typing support)
    if hasattr(cart, 'subtotal'):
        cart_subtotal = cart.subtotal
    elif isinstance(cart, dict) and 'subtotal' in cart:
        cart_subtotal = cart['subtotal']
    else:
        from apps.orders.cart import CartService
        cart_service = CartService()
        cart_subtotal = cart_service.calculate_subtotal(user.id)

    cart_subtotal = Decimal(str(cart_subtotal))

    if cart_subtotal < coupon.min_order_value:
        return None, 'COUPON_MIN_ORDER_NOT_MET'

    # Retrieve restaurant from cart (duck-typing support)
    if hasattr(cart, 'restaurant'):
        cart_restaurant = cart.restaurant
    elif isinstance(cart, dict) and 'restaurant' in cart:
        cart_restaurant = cart['restaurant']
    else:
        cart_restaurant_id = None
        if hasattr(cart, 'restaurant_id'):
            cart_restaurant_id = cart.restaurant_id
        elif isinstance(cart, dict) and 'restaurant_id' in cart:
            cart_restaurant_id = cart['restaurant_id']
        
        from apps.restaurants.models import RestaurantProfile
        try:
            cart_restaurant = RestaurantProfile.objects.get(id=cart_restaurant_id) if cart_restaurant_id else None
        except RestaurantProfile.DoesNotExist:
            cart_restaurant = None

    if coupon.restaurant and coupon.restaurant != cart_restaurant:
        return None, 'COUPON_WRONG_RESTAURANT'

    if coupon.first_order_only and user.orders.exists():
        return None, 'COUPON_FIRST_ORDER_ONLY'

    return coupon, None


def apply_coupon(coupon: Coupon, subtotal: Decimal, delivery_fee: Decimal) -> dict:
    """Returns {'discount': Decimal, 'new_total': Decimal, 'delivery_fee': Decimal}"""
    subtotal = Decimal(str(subtotal))
    delivery_fee = Decimal(str(delivery_fee))
    discount = Decimal('0')

    discount_value = Decimal(str(coupon.discount_value)) if coupon.discount_value is not None else Decimal('0.00')
    max_discount_cap = Decimal(str(coupon.max_discount_cap)) if coupon.max_discount_cap is not None else None

    if coupon.discount_type == 'percentage':
        discount = subtotal * (discount_value / Decimal('100'))
        if max_discount_cap is not None:
            discount = min(discount, max_discount_cap)

    elif coupon.discount_type == 'fixed':
        discount = min(discount_value, subtotal)

    elif coupon.discount_type == 'free_delivery':
        return {
            'discount':     delivery_fee,
            'new_total':    subtotal,
            'delivery_fee': Decimal('0.00')
        }

    new_total = subtotal - discount + delivery_fee
    # Total cannot be negative
    new_total = max(Decimal('0.00'), new_total)

    return {
        'discount':     discount.quantize(Decimal('0.01')),
        'new_total':    new_total.quantize(Decimal('0.01')),
        'delivery_fee': delivery_fee.quantize(Decimal('0.01')),
    }
