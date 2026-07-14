import re
import logging
from django.db import transaction
from common.fields import GIS_ENABLED
from apps.drivers.models import DriverProfile
from apps.restaurants.services import calculate_haversine_distance
from apps.notifications.services import NotificationService

if GIS_ENABLED:
    from django.contrib.gis.geos import Point
    from django.contrib.gis.db.models.functions import Distance
    from django.contrib.gis.measure import D

logger = logging.getLogger(__name__)


def _extract_coords(location):
    """Extract (latitude, longitude) from a location value.
    
    Handles MockPoint objects (with .y/.x), GIS Point objects, and raw WKT strings.
    Returns (lat, lng) tuple.
    """
    if hasattr(location, 'y') and hasattr(location, 'x'):
        return location.y, location.x
    # Parse WKT string e.g. "SRID=4326;POINT (32.49 37.87)"
    pattern = r'POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)'
    match = re.search(pattern, str(location), re.IGNORECASE)
    if match:
        lng = float(match.group(1))
        lat = float(match.group(2))
        return lat, lng
    raise ValueError(f"Cannot extract coordinates from location: {location}")


def get_nearby_drivers(restaurant_location, radius_km: float):
    """Retrieve available and approved drivers within radius_km ordered by distance.
    
    Uses PostGIS/GeoDjango ORM in production and fallback Haversine calculations in development.
    """
    if GIS_ENABLED:
        return DriverProfile.objects.annotate(
            distance=Distance('current_location', restaurant_location)
        ).filter(
            distance__lte=D(km=radius_km),
            is_available=True,
            is_approved=True
        ).order_by('distance')
    else:
        # Development in-memory fallback
        lat, lng = _extract_coords(restaurant_location)
        drivers = list(DriverProfile.objects.filter(is_available=True, is_approved=True))
        results = []
        for d in drivers:
            if d.current_location is None:
                continue
            d_lat, d_lng = _extract_coords(d.current_location)
            dist = calculate_haversine_distance(lat, lng, d_lat, d_lng)
            if dist <= radius_km:
                d.distance = dist
                results.append(d)
        results.sort(key=lambda x: x.distance)
        return results


def assign_driver_to_order_step(order_id, radius_km=5.0, attempt=1):
    """Finds the nearest available drivers and notifies them.
    Schedules the next escalation check if no driver accepts.
    """
    from apps.orders.models import Order
    try:
        order = Order.objects.get(id=order_id)
    except Order.DoesNotExist:
        logger.error(f"Order #{order_id} not found for driver assignment step.")
        return

    # If order is not ready or already has a driver, do nothing
    if order.status != Order.Status.READY or order.driver is not None:
        logger.info(f"Order #{order_id} is already assigned or not ready. Status: {order.status}, Driver: {order.driver}")
        return

    if attempt == 3:
        # 15 minutes have passed, flag for admin intervention
        flag_order_for_admin(order)
        return

    # Find available drivers within radius_km
    drivers = get_nearby_drivers(order.restaurant.location, radius_km)
    
    # Notify the top 3 closest drivers
    notified_drivers = []
    if drivers:
        top_drivers = list(drivers)[:3]
        notification_service = NotificationService()
        for d in top_drivers:
            notification_service.create_notification(
                user=d.user,
                title="New Order Available",
                body=f"Order #{order.id} is ready for pickup at {order.restaurant.name}.",
                type='new_order_alert',
                data={'order_id': order.id}
            )
            notified_drivers.append(d.id)
        logger.info(f"Notified drivers {notified_drivers} for Order #{order.id} within {radius_km}km (attempt {attempt}).")

    # Schedule next check/escalation step
    if attempt == 1:
        # Schedule next check in 5 minutes (expand to 10km)
        from apps.orders.tasks import check_driver_assignment
        check_driver_assignment.apply_async((order_id, 10.0, 2), countdown=300)
    elif attempt == 2:
        # Schedule check in 10 minutes (reaching 15 minutes total) to flag for admin
        from apps.orders.tasks import check_driver_assignment
        check_driver_assignment.apply_async((order_id, 15.0, 3), countdown=600)


def flag_order_for_admin(order):
    """Notifies all staff/admin users about the unassigned order."""
    from django.contrib.auth import get_user_model
    User = get_user_model()
    admins = User.objects.filter(is_staff=True)
    notification_service = NotificationService()
    for admin in admins:
        notification_service.create_notification(
            user=admin,
            title="Unassigned Order Alert",
            body=f"Order #{order.id} has been ready for 15 minutes and remains unassigned.",
            type='admin_intervention',
            data={'order_id': order.id}
        )
    logger.warning(f"Order #{order.id} flagged for admin intervention.")
