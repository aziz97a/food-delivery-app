from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg

from apps.orders.models import Order
from .models import Review


def create_review(order_id, customer, food_rating, delivery_rating=None, comment="") -> Review:
    """Create a Review for a delivered order.
    
    Verifies that the order is delivered, belongs to the customer, and has no existing review.
    Executes in a transaction and triggers rating updates.
    """
    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        raise ValidationError({'order': "Order not found."})

    if order.status != Order.Status.DELIVERED:
        raise ValidationError({'order': "Reviews can only be submitted after the order has been delivered."})

    if order.customer != customer:
        raise ValidationError({'order': "You can only review your own orders."})

    if hasattr(order, 'review'):
        raise ValidationError({'order': "This order has already been reviewed."})

    with transaction.atomic():
        review = Review.objects.create(
            order=order,
            customer=customer,
            restaurant=order.restaurant,
            driver=order.driver,
            food_rating=food_rating,
            delivery_rating=delivery_rating,
            comment=comment
        )
        
        # Trigger updates
        recalculate_restaurant_rating(order.restaurant.id)
        if order.driver:
            recalculate_driver_rating(order.driver.id)

    return review


def recalculate_restaurant_rating(restaurant_id):
    """Recomputes RestaurantProfile.avg_rating from all reviews."""
    from apps.restaurants.models import RestaurantProfile
    
    avg_rating = Review.objects.filter(restaurant_id=restaurant_id).aggregate(avg=Avg('food_rating'))['avg']
    avg_val = round(float(avg_rating or 0.0), 2)
    
    RestaurantProfile.objects.filter(id=restaurant_id).update(avg_rating=avg_val)
    return avg_val


def recalculate_driver_rating(driver_id):
    """Recomputes DriverProfile.avg_rating from all reviews."""
    from apps.drivers.models import DriverProfile
    
    avg_rating = Review.objects.filter(driver_id=driver_id, delivery_rating__isnull=False).aggregate(avg=Avg('delivery_rating'))['avg']
    avg_val = round(float(avg_rating or 0.0), 2)
    
    DriverProfile.objects.filter(id=driver_id).update(avg_rating=avg_val)
    return avg_val
