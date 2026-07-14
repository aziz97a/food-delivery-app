import logging
from decimal import Decimal
from django.db import transaction
from django.core.exceptions import ValidationError

from apps.restaurants.models import RestaurantProfile, MenuItem
from apps.restaurants.services import calculate_haversine_distance
from .cart import CartService
from .models import Order, OrderItem
from .tasks import send_order_confirmation, notify_restaurant_new_order, auto_cancel_unpaid_order

logger = logging.getLogger(__name__)


def calculate_delivery_fee(restaurant_location, delivery_location) -> Decimal:
    """Calculate the delivery fee based on geodesic distance.
    
    Formula: base $2.50 + $0.75 per km
    Minimum: $2.50
    Maximum cap: $15.00
    """
    # location.y is latitude, location.x is longitude
    dist_km = calculate_haversine_distance(
        restaurant_location.y, restaurant_location.x,
        delivery_location.y, delivery_location.x
    )
    
    base_fee = Decimal('2.50')
    per_km_rate = Decimal('0.75')
    fee = base_fee + (Decimal(str(dist_km)) * per_km_rate)
    
    # Cap between 2.50 and 15.00
    return max(Decimal('2.50'), min(Decimal('15.00'), fee.quantize(Decimal('0.01'))))


def create_order(customer, delivery_address: str, delivery_location, coupon_code=None) -> Order:
    """Create a new Order and snapshots the items from the user's cart.
    
    Executes all checks and operations in a single database transaction.
    Clears the Redis cart on success.
    
    Raises:
        ValidationError: If the cart is empty or some items are invalid.
    """
    if not customer.is_verified:
        raise ValidationError({'phone': 'Phone verification is required before placing an order.'})

    cart_service = CartService()
    cart = cart_service.get_cart(customer.id)
    
    if not cart['items']:
        raise ValidationError({'cart': 'Cannot place an order with an empty cart.'})
        
    try:
        restaurant = RestaurantProfile.objects.get(id=cart['restaurant_id'])
    except RestaurantProfile.DoesNotExist:
        raise ValidationError({'restaurant': 'Restaurant profile not found.'})

    if not restaurant.is_active:
        raise ValidationError({'restaurant': 'This restaurant is currently unavailable.'})
        
    # Start atomic transaction
    with transaction.atomic():
        # 1. Calculate subtotal
        subtotal = cart_service.calculate_subtotal(customer.id)
        
        # 2. Calculate delivery fee
        delivery_fee = calculate_delivery_fee(restaurant.location, delivery_location)
        
        # 3. Apply coupon / discount
        coupon_obj = None
        discount_amount = Decimal('0.00')
        
        if coupon_code:
            from apps.promotions.services import validate_coupon, apply_coupon
            cart_wrapper = {
                'subtotal': subtotal,
                'restaurant': restaurant,
            }
            coupon_obj, error_code = validate_coupon(coupon_code, customer, cart_wrapper, lock=True)
            if error_code:
                raise ValidationError({'coupon': error_code})
            
            result = apply_coupon(coupon_obj, subtotal, delivery_fee)
            discount_amount = result['discount']
            delivery_fee = result['delivery_fee']
            total = result['new_total']
        else:
            total = subtotal + delivery_fee
        
        # 4. Create Order
        order = Order.objects.create(
            customer=customer,
            restaurant=restaurant,
            status=Order.Status.PENDING,
            delivery_address=delivery_address,
            delivery_location=delivery_location,
            subtotal=subtotal,
            delivery_fee=delivery_fee,
            coupon=coupon_obj,
            discount_amount=discount_amount,
            total=total,
            notes=cart.get('notes', '')
        )
        
        if coupon_obj:
            from apps.promotions.models import CouponUsage
            CouponUsage.objects.create(
                coupon=coupon_obj,
                user=customer,
                order=order,
                discount_applied=discount_amount
            )
        
        # 5. Create OrderItems (Snapshotting prices and options)
        menu_item_ids = [item['menu_item_id'] for item in cart['items'].values()]
        db_items = {
            item.id: item
            for item in MenuItem.objects.filter(id__in=menu_item_ids).prefetch_related('options')
        }
        
        for cart_item in cart['items'].values():
            menu_item = db_items.get(cart_item['menu_item_id'])
            if not menu_item:
                raise ValidationError({'items': f"Menu item #{cart_item['menu_item_id']} no longer exists."})
            if not menu_item.is_available or menu_item.restaurant_id != restaurant.id:
                raise ValidationError({'items': f"Menu item #{menu_item.id} is no longer available."})

            # Calculate snapshotted unit price (base price + option extras)
            base_price = menu_item.price
            selected_options = cart_service.validate_options(menu_item, cart_item.get('options', []))
            option_extra = cart_service.calculate_options_extra(selected_options)
                
            unit_price = base_price + option_extra
            
            OrderItem.objects.create(
                order=order,
                menu_item=menu_item,
                quantity=cart_item['quantity'],
                unit_price=unit_price,
                options=selected_options
            )
            
        # 6. Clear cart from Redis
        cart_service.clear(customer.id)
        
    # Trigger notification tasks asynchronously via Celery (outside atomic block)
    transaction.on_commit(lambda: send_order_confirmation.delay(order.id))
    transaction.on_commit(lambda: notify_restaurant_new_order.delay(order.id))
    # Schedule auto-cancellation after 15 minutes
    transaction.on_commit(lambda: auto_cancel_unpaid_order.apply_async((order.id,), countdown=900))
    
    return order


VALID_TRANSITIONS = {
    'pending': ['confirmed', 'cancelled'],
    'confirmed': ['preparing', 'cancelled'],
    'preparing': ['ready'],
    'ready': ['picked_up'],
    'picked_up': ['delivered'],
    'delivered': [],
    'cancelled': [],
}


def transition_order(order: Order, new_status: str, actor) -> Order:
    """Transition an order's status enforcing strict state machine and role-based permissions.
    
    Raises:
        ValidationError: If the transition is invalid or the actor lacks permission.
    """
    old_status = order.status
    if new_status not in VALID_TRANSITIONS.get(old_status, []):
        raise ValidationError({'status': f"Invalid status transition from {old_status} to {new_status}."})
        
    # Verify actor permissions
    if actor == 'system':
        pass
    elif hasattr(actor, 'is_staff') and actor.is_staff:
        pass
    else:
        # Check role-specific permissions
        if new_status == 'confirmed':
            # Only the restaurant owner can confirm
            if actor.role != 'restaurant' or order.restaurant.user != actor:
                raise ValidationError({'permission': 'Only the restaurant owner can confirm this order.'})
        elif new_status == 'cancelled':
            # Customer can only cancel if it is pending
            if actor.role == 'customer':
                if order.customer != actor:
                    raise ValidationError({'permission': 'You can only cancel your own orders.'})
                if old_status != 'pending':
                    raise ValidationError({'permission': 'Customers can only cancel pending orders.'})
            # Restaurant owner can cancel if pending or confirmed
            if actor.role == 'restaurant' and order.restaurant.user != actor:
                raise ValidationError({'permission': 'Only the restaurant owner can cancel this order.'})
            # Drivers cannot cancel orders
            if actor.role == 'driver':
                raise ValidationError({'permission': 'Drivers cannot cancel orders.'})
        elif new_status in ('preparing', 'ready'):
            # Only the restaurant owner can transition to preparing or ready
            if actor.role != 'restaurant' or order.restaurant.user != actor:
                raise ValidationError({'permission': 'Only the restaurant owner can update order preparation status.'})
        elif new_status in ('picked_up', 'delivered'):
            # Only the assigned driver can mark as picked up or delivered
            if actor.role != 'driver' or (order.driver and order.driver.user != actor):
                raise ValidationError({'permission': 'Only the assigned driver can update delivery status.'})

    order.status = new_status
    order.save()
    return order
