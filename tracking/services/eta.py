import logging
from geopy.distance import geodesic

logger = logging.getLogger(__name__)


def estimate_eta(driver_lat: float, driver_lng: float, dest_lat: float, dest_lng: float) -> int:
    """Estimates the travel time (ETA) in minutes from current position to destination.
    
    Formula: geodesic distance / average speed (30 km/h or 0.5 km/min).
    Returns a minimum of 1 minute.
    """
    try:
        driver_coords = (driver_lat, driver_lng)
        dest_coords = (dest_lat, dest_lng)
        
        distance_km = geodesic(driver_coords, dest_coords).km
        
        # 30 km/h = 0.5 km/minute
        eta_minutes = int(distance_km / 0.5)
        
        return max(1, eta_minutes)
    except Exception as e:
        logger.error(f"Error calculating ETA: {e}")
        # Default fallback
        return 10
