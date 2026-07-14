from django.conf import settings
from django.db import models

from common.fields import LocationField
from common.mixins import TimestampMixin


class DriverProfile(TimestampMixin, models.Model):
    """Profile model for delivery drivers containing license and availability data."""
    VEHICLE_CHOICES = [
        ('bike', 'Bike'),
        ('car', 'Car'),
        ('scooter', 'Scooter'),
    ]

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='driver_profile'
    )
    vehicle_type = models.CharField(max_length=20, choices=VEHICLE_CHOICES)
    license_plate = models.CharField(max_length=20)
    is_available = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=True)
    current_location = LocationField(null=True, blank=True)
    last_location_update = models.DateTimeField(null=True, blank=True)
    total_deliveries = models.PositiveIntegerField(default=0)
    avg_rating = models.DecimalField(max_digits=3, decimal_places=2, default=0.00)

    class Meta:
        db_table = 'driver_profiles'
        verbose_name = 'Driver Profile'
        verbose_name_plural = 'Driver Profiles'

    def __str__(self):
        return f"{self.user.username} - {self.vehicle_type}"


class DriverEarnings(TimestampMixin, models.Model):
    """Stores earnings for each order delivered by a driver."""
    driver = models.ForeignKey(
        DriverProfile,
        on_delete=models.CASCADE,
        related_name='earnings'
    )
    order = models.OneToOneField(
        'orders.Order',
        on_delete=models.CASCADE,
        related_name='driver_earnings'
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    is_paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'driver_earnings'
        verbose_name = 'Driver Earnings'
        verbose_name_plural = 'Driver Earnings Records'

    def __str__(self):
        return f"Earnings #{self.id} - Driver: {self.driver.user.username}, Order #{self.order.id}: {self.amount}"
