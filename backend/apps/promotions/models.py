from django.conf import settings
from django.db import models
from common.mixins import TimestampMixin


class Coupon(TimestampMixin, models.Model):
    DISCOUNT_TYPE = [
        ('percentage', 'Percentage Off'),
        ('fixed',      'Fixed Amount Off'),
        ('free_delivery', 'Free Delivery'),
    ]
    code              = models.CharField(max_length=30, unique=True, db_index=True)
    discount_type     = models.CharField(max_length=20, choices=DISCOUNT_TYPE)
    discount_value    = models.DecimalField(max_digits=10, decimal_places=2)   # e.g. 20.00 for 20% or $20
    min_order_value   = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)   # minimum subtotal to qualify
    max_discount_cap  = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)   # e.g. cap 20% at $15 max
    usage_limit       = models.PositiveIntegerField(null=True, blank=True)   # total redemptions allowed
    per_user_limit    = models.PositiveIntegerField(default=1)   # per-customer cap
    valid_from        = models.DateTimeField()
    valid_until       = models.DateTimeField()
    is_active         = models.BooleanField(default=True)
    
    # Scope — null means platform-wide
    restaurant        = models.ForeignKey('restaurants.RestaurantProfile', null=True, blank=True, on_delete=models.CASCADE, related_name='coupons')
    applicable_items  = models.ManyToManyField('restaurants.MenuItem', blank=True, related_name='coupons')  # item-specific
    first_order_only  = models.BooleanField(default=False)
    created_by        = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='created_coupons')

    class Meta:
        db_table = 'coupons'
        verbose_name = 'Coupon'
        verbose_name_plural = 'Coupons'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.code} ({self.get_discount_type_display()})"


class CouponUsage(TimestampMixin, models.Model):
    """Tracks every redemption. Used to enforce per_user_limit and usage_limit."""
    coupon           = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name='usages')
    user             = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='coupon_usages')
    order            = models.ForeignKey('orders.Order', on_delete=models.CASCADE, related_name='coupon_usages')
    discount_applied = models.DecimalField(max_digits=10, decimal_places=2)   # actual amount saved on this order
    used_at          = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'coupon_usages'
        verbose_name = 'Coupon Usage'
        verbose_name_plural = 'Coupon Usages'
        unique_together = [('coupon', 'order')]   # one coupon usage per order

    def __str__(self):
        return f"{self.user.username} - {self.coupon.code} (Order #{self.order.id})"


class RestaurantOffer(TimestampMixin, models.Model):
    """Auto-applied offers set by restaurant owners (no code required)."""
    OFFER_TYPE = [
        ('bogo','Buy X Get Y'),
        ('flash_sale','Flash Sale'),
        ('bundle','Bundle Deal'),
        ('free_delivery','Free Delivery')
    ]
    restaurant    = models.ForeignKey('restaurants.RestaurantProfile', on_delete=models.CASCADE, related_name='offers')
    offer_type    = models.CharField(max_length=20, choices=OFFER_TYPE)
    title         = models.CharField(max_length=200)   # displayed to customer
    description   = models.TextField()
    config        = models.JSONField(default=dict)   # flexible: {'buy_qty':2,'get_qty':1,'item_id':5}
    valid_from    = models.DateTimeField()
    valid_until   = models.DateTimeField(null=True, blank=True)   # null = no expiry
    is_active     = models.BooleanField(default=True)
    display_badge = models.BooleanField(default=True)  # show on restaurant card in listing

    class Meta:
        db_table = 'restaurant_offers'
        verbose_name = 'Restaurant Offer'
        verbose_name_plural = 'Restaurant Offers'
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.restaurant.name} - {self.title} ({self.get_offer_type_display()})"
