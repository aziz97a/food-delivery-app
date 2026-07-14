import json
import time
import logging
from django.db.models.signals import post_save
from django.dispatch import receiver
from django.db import transaction
import redis as redis_lib
from django.conf import settings

from apps.orders.models import Order

logger = logging.getLogger(__name__)


@receiver(post_save, sender=Order)
def on_order_status_change(sender, instance, **kwargs):
    """Signal receiver that fires when an Order status changes.
    
    1. Publishes status update to Redis for real-time WebSocket broadcasting.
    2. Logs the transition for auditing.
    3. Dispatches async Celery tasks for notifications, driver assignment, and earnings.
    """
    if kwargs.get('created', False):
        # Initial creation - status is pending. Handled explicitly in create_order()
        logger.info(f"Order #{instance.id} created as PENDING.")
        return

    # Detect if status has changed
    if instance.tracker.has_changed('status'):
        new_status = instance.status
        old_status = instance.tracker.previous('status')
        logger.info(f"Order #{instance.id} transitioned status: {old_status} -> {new_status}")

        try:
            # Publish to Redis channel for FastAPI tracking service
            r = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
            r.publish(
                f'order:{instance.id}:status',
                json.dumps({'status': new_status, 'ts': time.time()})
            )
            logger.info(f"Published status update to Redis channel: order:{instance.id}:status")
        except Exception as e:
            logger.error(f"Failed to publish status update to Redis for Order #{instance.id}: {e}")

        # Dispatch Celery tasks using transaction.on_commit
        from apps.orders.tasks import (
            send_order_status_update,
            notify_drivers_ready_order,
            update_driver_earnings,
            send_delivery_review_prompt
        )

        transaction.on_commit(lambda: send_order_status_update.delay(instance.id))

        if new_status == Order.Status.READY:
            transaction.on_commit(lambda: notify_drivers_ready_order.delay(instance.id))
        elif new_status == Order.Status.DELIVERED:
            transaction.on_commit(lambda: update_driver_earnings.delay(instance.id))
            transaction.on_commit(lambda: send_delivery_review_prompt.apply_async((instance.id,), countdown=300))
