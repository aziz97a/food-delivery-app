from django.conf import settings
from django.db import models
from django.contrib.postgres.fields import ArrayField

from common.mixins import TimestampMixin
from common.fields import LocationField


class RestaurantProfile(TimestampMixin, models.Model):
    """Profile model for restaurant users containing operational and location data."""
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='restaurant_profile',
        help_text='User associated with this restaurant.'
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default='')
    location = LocationField()
    address = models.TextField()
    cuisine_types = ArrayField(models.CharField(max_length=50))
    opens_at = models.TimeField()
    closes_at = models.TimeField()
    avg_rating = models.DecimalField(max_digits=3, decimal_places=2, default=0.0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'restaurant_profiles'
        verbose_name = 'Restaurant Profile'
        verbose_name_plural = 'Restaurant Profiles'

    def __str__(self):
        return self.name


class MenuCategory(TimestampMixin, models.Model):
    """Categorizes menu items for a specific restaurant (e.g. Appetizers, Desserts)."""
    restaurant = models.ForeignKey(
        RestaurantProfile,
        on_delete=models.CASCADE,
        related_name='categories'
    )
    name = models.CharField(max_length=100)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'menu_categories'
        verbose_name = 'Menu Category'
        verbose_name_plural = 'Menu Categories'
        ordering = ['sort_order', 'id']

    def __str__(self):
        return f"{self.restaurant.name} - {self.name}"


class MenuItem(TimestampMixin, models.Model):
    """An individual dish or item on a restaurant's menu."""
    restaurant = models.ForeignKey(
        RestaurantProfile,
        on_delete=models.CASCADE,
        related_name='menu_items'
    )
    category = models.ForeignKey(
        MenuCategory,
        on_delete=models.CASCADE,
        related_name='items'
    )
    name = models.CharField(max_length=200)
    description = models.TextField()
    price = models.DecimalField(max_digits=8, decimal_places=2)
    image = models.ImageField(upload_to='menu/', null=True, blank=True)
    is_available = models.BooleanField(default=True)
    prep_minutes = models.PositiveIntegerField(default=15)

    class Meta:
        db_table = 'menu_items'
        verbose_name = 'Menu Item'
        verbose_name_plural = 'Menu Items'

    def __str__(self):
        return f"{self.name} ({self.price})"


class MenuItemOption(TimestampMixin, models.Model):
    """Customization options for a menu item (e.g. extra cheese, size)."""
    item = models.ForeignKey(
        MenuItem,
        on_delete=models.CASCADE,
        related_name='options'
    )
    name = models.CharField(max_length=100)
    choices = models.JSONField(help_text="List of choices: [{'label': 'Large', 'extra_price': 2.00}]")

    class Meta:
        db_table = 'menu_item_options'
        verbose_name = 'Menu Item Option'
        verbose_name_plural = 'Menu Item Options'

    def __str__(self):
        return f"{self.item.name} - {self.name}"
