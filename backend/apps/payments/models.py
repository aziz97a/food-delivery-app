from django.db import models
from common.mixins import TimestampMixin


class Payment(TimestampMixin, models.Model):
    """Tracks payment intents, references, and capture states for orders."""
    
    class Provider(models.TextChoices):
        STRIPE = 'stripe', 'Stripe'
        IYZICO = 'iyzico', 'Iyzico'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        FAILED = 'failed', 'Failed'
        REFUNDED = 'refunded', 'Refunded'

    order = models.OneToOneField(
        'orders.Order',
        on_delete=models.CASCADE,
        related_name='payment'
    )
    provider = models.CharField(
        max_length=20,
        choices=Provider.choices
    )
    provider_ref = models.CharField(
        max_length=200,
        unique=True,
        db_index=True
    )
    amount = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    paid_at = models.DateTimeField(
        null=True,
        blank=True
    )

    class Meta:
        db_table = 'payments'
        verbose_name = 'Payment'
        verbose_name_plural = 'Payments'
        ordering = ['-created_at']

    def __str__(self):
        return f"Payment {self.provider_ref} ({self.provider}) - {self.get_status_display()}"
