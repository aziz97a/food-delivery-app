from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator, MaxValueValidator
from common.mixins import TimestampMixin


class Review(TimestampMixin, models.Model):
    """Stores customer reviews for orders, covering food and delivery ratings."""
    order = models.OneToOneField(
        'orders.Order',
        on_delete=models.CASCADE,
        related_name='review'
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='reviews'
    )
    restaurant = models.ForeignKey(
        'restaurants.RestaurantProfile',
        on_delete=models.CASCADE,
        related_name='reviews'
    )
    driver = models.ForeignKey(
        'drivers.DriverProfile',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviews'
    )
    food_rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="Rating for food quality (1-5)"
    )
    delivery_rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        null=True,
        blank=True,
        help_text="Rating for delivery performance (1-5)"
    )
    comment = models.TextField(blank=True, default='')

    class Meta:
        db_table = 'reviews'
        verbose_name = 'Review'
        verbose_name_plural = 'Reviews'
        ordering = ['-created_at']

    def __str__(self):
        return f"Review #{self.id} for Order #{self.order.id} - Food: {self.food_rating}, Delivery: {self.delivery_rating}"
