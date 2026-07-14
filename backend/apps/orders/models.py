from django.conf import settings
from django.db import models
from model_utils import FieldTracker

from common.fields import LocationField
from common.mixins import TimestampMixin


class Order(TimestampMixin, models.Model):
    """Stores the checkout and lifecycle state of a customer's order."""
    
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        CONFIRMED = 'confirmed', 'Confirmed'
        PREPARING = 'preparing', 'Preparing'
        READY = 'ready', 'Ready'
        PICKED_UP = 'picked_up', 'Picked Up'
        DELIVERED = 'delivered', 'Delivered'
        CANCELLED = 'cancelled', 'Cancelled'

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='orders'
    )
    restaurant = models.ForeignKey(
        'restaurants.RestaurantProfile',
        on_delete=models.PROTECT,
        related_name='orders'
    )
    driver = models.ForeignKey(
        'drivers.DriverProfile',
        on_delete=models.SET_NULL,
        related_name='deliveries',
        null=True,
        blank=True
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    delivery_address = models.TextField()
    delivery_location = LocationField()
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    delivery_fee = models.DecimalField(max_digits=6, decimal_places=2)
    coupon = models.ForeignKey(
        'promotions.Coupon',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='orders'
    )
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    notes = models.TextField(blank=True, default='')
    estimated_delivery = models.DateTimeField(null=True, blank=True)

    # Track status changes to trigger signals and WebSockets
    tracker = FieldTracker(fields=['status'])

    class Meta:
        db_table = 'orders'
        verbose_name = 'Order'
        verbose_name_plural = 'Orders'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['customer', 'status'], name='order_cust_status_idx'),
            models.Index(fields=['restaurant', 'status', 'created_at'], name='order_rest_status_date_idx'),
            models.Index(fields=['driver', 'status'], name='order_driver_status_idx'),
        ]

    def __str__(self):
        return f"Order #{self.id} - {self.customer.username} ({self.get_status_display()})"


class OrderItem(TimestampMixin, models.Model):
    """Snapshot record of an individual menu item ordered, preserving the historical price."""
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name='items'
    )
    menu_item = models.ForeignKey(
        'restaurants.MenuItem',
        on_delete=models.PROTECT,
        related_name='order_items'
    )
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        help_text="Price of the item (with options) snapshotted at creation time."
    )
    options = models.JSONField(
        default=dict,
        help_text="Snapshot of the chosen options list at creation time."
    )

    class Meta:
        db_table = 'order_items'
        verbose_name = 'Order Item'
        verbose_name_plural = 'Order Items'

    def __str__(self):
        return f"{self.quantity} x {self.menu_item.name} for Order #{self.order.id}"
