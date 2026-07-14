import logging
from celery import shared_task
from django.db import transaction

logger = logging.getLogger(__name__)


@shared_task
def send_order_confirmation(order_id):
    """Async task to send order confirmation email/push to the customer."""
    from apps.orders.models import Order
    from apps.notifications.services import NotificationService
    try:
        order = Order.objects.get(id=order_id)
        title = "Order Confirmed"
        body = f"Thank you for your order! Order #{order.id} has been placed successfully."
        
        # Send push & save DB log
        NotificationService().create_notification(
            user=order.customer,
            title=title,
            body=body,
            type='order_confirmation',
            data={'order_id': order.id}
        )
        
        # Send email
        if order.customer.email:
            NotificationService().send_email(
                to=order.customer.email,
                subject="Your Order Confirmation",
                template_name="",  # Empty template name to trigger plain text fallback
                context={'message': body}
            )
        logger.info(f"Sending order confirmation for Order #{order.id} to {order.customer.email}")
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for sending confirmation.")


@shared_task
def notify_restaurant_new_order(order_id):
    """Async task to push notify restaurant owner about new pending order."""
    from apps.orders.models import Order
    from apps.notifications.services import NotificationService
    try:
        order = Order.objects.get(id=order_id)
        owner = order.restaurant.user
        title = "New Order Placed"
        body = f"You have a new order: Order #{order.id}."
        
        # Send push
        NotificationService().create_notification(
            user=owner,
            title=title,
            body=body,
            type='new_order_alert',
            data={'order_id': order.id}
        )
        
        # Send SMS
        if owner.phone:
            NotificationService().send_sms(owner.phone, body)
            
        logger.info(f"Notifying restaurant {order.restaurant.name} (Owner: {owner.username}) of new Order #{order.id}")
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for restaurant notification.")


@shared_task
def auto_cancel_unpaid_order(order_id):
    """Async task scheduled at order creation, executes 15 minutes later to cancel if unpaid."""
    from apps.orders.models import Order
    from apps.orders.services import transition_order
    
    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(id=order_id)
            if order.status == Order.Status.PENDING:
                is_unpaid = True
                if hasattr(order, 'payment') and order.payment.status == 'paid':
                    is_unpaid = False
                    
                if is_unpaid:
                    logger.info(f"Auto-cancelling unpaid Order #{order.id}")
                    transition_order(order, Order.Status.CANCELLED, actor='system')
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for auto-cancellation check.")
    except Exception as e:
        logger.error(f"Failed to auto-cancel order #{order_id}: {e}")


@shared_task
def notify_drivers_ready_order(order_id):
    """Triggers the driver assignment workflow starting at 5km search radius."""
    from apps.drivers.services import assign_driver_to_order_step
    logger.info(f"Triggering driver assignment for Order #{order_id}")
    assign_driver_to_order_step(order_id, radius_km=5.0, attempt=1)


@shared_task
def check_driver_assignment(order_id, radius_km, attempt):
    """Escalation check task: expands assignment search radius or flags order for admin."""
    from apps.drivers.services import assign_driver_to_order_step
    logger.info(f"Checking driver assignment for Order #{order_id} at {radius_km}km (attempt {attempt})")
    assign_driver_to_order_step(order_id, radius_km=radius_km, attempt=attempt)


@shared_task
def send_order_status_update(order_id):
    """Dispatches FCM push/notification to the customer on order status change."""
    from apps.orders.models import Order
    from apps.notifications.services import NotificationService
    try:
        order = Order.objects.get(id=order_id)
        title = f"Order #{order.id} Status Update"
        body = f"Your order is now {order.get_status_display()}."
        NotificationService().create_notification(
            user=order.customer,
            title=title,
            body=body,
            type='order_status_update',
            data={'order_id': order.id, 'status': order.status}
        )
        logger.info(f"Dispatched status update to customer for Order #{order.id}: {order.status}")
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for status update notification.")


@shared_task
def update_driver_earnings(order_id):
    """Calculates and records driver earnings and increments driver's total deliveries."""
    from apps.orders.models import Order
    from apps.drivers.models import DriverEarnings
    try:
        with transaction.atomic():
            order = Order.objects.select_for_update().get(id=order_id)
            if order.status != Order.Status.DELIVERED:
                logger.warning(f"Order #{order_id} is not in delivered state. Skipping earnings update.")
                return
            if not order.driver:
                logger.warning(f"Order #{order_id} has no assigned driver. Skipping earnings update.")
                return
                
            # Avoid duplicate earnings creation
            if hasattr(order, 'driver_earnings'):
                logger.info(f"Earnings already recorded for Order #{order.id}.")
                return
                
            # Record earnings (using order's delivery fee)
            DriverEarnings.objects.create(
                driver=order.driver,
                order=order,
                amount=order.delivery_fee
            )
            
            # Increment total deliveries
            order.driver.total_deliveries += 1
            order.driver.save(update_fields=['total_deliveries'])
            
            logger.info(f"Updated earnings and deliveries count for driver {order.driver.user.username} on Order #{order.id}")
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for updating driver earnings.")


@shared_task
def send_delivery_review_prompt(order_id):
    """Dispatches SMS and push prompting customer to review the delivery."""
    from apps.orders.models import Order
    from apps.notifications.services import NotificationService
    try:
        order = Order.objects.get(id=order_id)
        if order.status != Order.Status.DELIVERED:
            logger.warning(f"Order #{order_id} is not delivered. Skipping review prompt.")
            return
            
        msg = f"How was your order? Please review your delivery for Order #{order.id} here!"
        notification_service = NotificationService()
        
        # Send push
        notification_service.create_notification(
            user=order.customer,
            title="Rate Your Experience",
            body=msg,
            type='review_prompt',
            data={'order_id': order.id}
        )
        
        # Send SMS (if phone is set)
        if order.customer.phone:
            notification_service.send_sms(order.customer.phone, msg)
            
        logger.info(f"Review prompt sent to customer {order.customer.username} for Order #{order.id}")
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for review prompt.")


@shared_task
def recalculate_restaurant_rating_task(restaurant_id):
    """Async task to recalculate restaurant profile rating."""
    from apps.reviews.services import recalculate_restaurant_rating
    recalculate_restaurant_rating(restaurant_id)
    logger.info(f"Recalculated rating for Restaurant #{restaurant_id}")


# --- Periodic Celery Beat Tasks ---

@shared_task
def generate_daily_restaurant_report():
    """Daily task running at 23:00 to compile and email restaurant metrics."""
    from apps.restaurants.models import RestaurantProfile
    from apps.orders.models import Order
    from django.utils import timezone
    from apps.notifications.services import NotificationService
    
    today = timezone.now().date()
    restaurants = RestaurantProfile.objects.filter(is_active=True)
    notification_service = NotificationService()
    
    for r in restaurants:
        orders = Order.objects.filter(
            restaurant=r,
            created_at__date=today,
            status=Order.Status.DELIVERED
        )
        total_orders = orders.count()
        total_sales = sum(o.subtotal for o in orders)
        
        subject = f"Daily Sales Report - {today}"
        message = f"Hello {r.name},\n\nHere is your daily report for {today}:\nTotal Orders: {total_orders}\nTotal Revenue: ${total_sales}\n\nThank you!"
        
        if r.user.email:
            notification_service.send_email(
                to=r.user.email,
                subject=subject,
                template_name="",  # Empty template name to trigger plain text fallback
                context={'message': message}
            )
    logger.info("Daily restaurant reports generated.")


@shared_task
def process_driver_payout():
    """Weekly cron task running on Sunday to aggregate and close unpaid driver earnings."""
    from apps.drivers.models import DriverEarnings
    from django.utils import timezone
    from django.db.models import Sum
    
    unpaid = DriverEarnings.objects.filter(is_paid=False)
    if not unpaid.exists():
        logger.info("No unpaid driver earnings to process.")
        return
        
    driver_sums = unpaid.values('driver__id', 'driver__user__username').annotate(total=Sum('amount'))
    
    now = timezone.now()
    updated = unpaid.update(is_paid=True, paid_at=now)
    
    for entry in driver_sums:
        logger.info(f"Paid driver {entry['driver__user__username']} total weekly amount: ${entry['total']}")
    logger.info(f"Processed weekly payout for {len(driver_sums)} drivers. Closed {updated} records.")


@shared_task
def purge_expired_carts():
    """Daily task to audit cart keys in Redis."""
    from django.conf import settings
    import redis as redis_lib
    
    r = redis_lib.from_url(settings.REDIS_URL, decode_responses=True)
    keys = r.keys("cart:*")
    logger.info(f"Purging/Auditing carts: {len(keys)} active carts currently in Redis.")


@shared_task
def backup_db_to_r2():
    """Backup PostgreSQL database using pg_dump and upload to Cloudflare R2."""
    import os
    import subprocess
    import tempfile
    from django.conf import settings
    from django.utils import timezone
    import boto3
    from botocore.exceptions import ClientError
    
    db_config = settings.DATABASES['default']
    if 'postgresql' not in db_config['ENGINE'] and 'postgis' not in db_config['ENGINE']:
        logger.info("Database engine is not PostgreSQL/PostGIS. Skipping backup.")
        return
        
    db_name = db_config['NAME']
    db_user = db_config['USER']
    db_pass = db_config.get('PASSWORD', '')
    db_host = db_config.get('HOST', 'localhost')
    db_port = db_config.get('PORT', '5432')
    
    timestamp = timezone.now().strftime('%Y%m%d_%H%M%S')
    filename = f"backup_{db_name}_{timestamp}.sql"
    
    temp_dir = tempfile.gettempdir()
    dump_path = os.path.join(temp_dir, filename)
    
    env = os.environ.copy()
    if db_pass:
        env['PGPASSWORD'] = db_pass
        
    cmd = [
        'pg_dump',
        '-h', str(db_host),
        '-p', str(db_port),
        '-U', str(db_user),
        '-F', 'p',
        '-d', str(db_name),
        '-f', dump_path
    ]
    
    logger.info(f"Running pg_dump command to generate: {filename}")
    try:
        subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
        logger.info("pg_dump completed successfully.")
    except subprocess.CalledProcessError as e:
        logger.error(f"pg_dump failed with exit code {e.returncode}: {e.stderr}")
        return
        
    aws_key = getattr(settings, 'AWS_ACCESS_KEY_ID', os.environ.get('R2_ACCESS_KEY_ID'))
    aws_secret = getattr(settings, 'AWS_SECRET_ACCESS_KEY', os.environ.get('R2_SECRET_ACCESS_KEY'))
    bucket_name = getattr(settings, 'AWS_STORAGE_BUCKET_NAME', os.environ.get('R2_BUCKET_NAME'))
    
    account_id = os.environ.get('R2_ACCOUNT_ID')
    endpoint_url = getattr(settings, 'AWS_S3_ENDPOINT_URL', f"https://{account_id}.r2.cloudflarestorage.com" if account_id else None)
    
    if not (aws_key and aws_secret and bucket_name and endpoint_url):
        logger.warning(f"Cloudflare R2 credentials are not configured. Backup file created locally but not uploaded: {dump_path}")
        return
        
    logger.info(f"Uploading database backup {filename} to Cloudflare R2 bucket {bucket_name}...")
    try:
        s3 = boto3.client(
            's3',
            endpoint_url=endpoint_url,
            aws_access_key_id=aws_key,
            aws_secret_access_key=aws_secret,
        )
        s3.upload_file(dump_path, bucket_name, f"backups/{filename}")
        logger.info(f"Successfully uploaded {filename} to backups/{filename} in R2.")
        os.remove(dump_path)
    except ClientError as e:
        logger.error(f"Failed to upload backup to R2: {e}")
    except Exception as e:
        logger.error(f"Error during R2 upload: {e}")
