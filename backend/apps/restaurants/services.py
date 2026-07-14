import math
from common.fields import GIS_ENABLED
from .models import RestaurantProfile

if GIS_ENABLED:
    from django.contrib.gis.geos import Point
    from django.contrib.gis.db.models.functions import Distance
    from django.contrib.gis.measure import D


def calculate_haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate the great-circle distance between two points in kilometers."""
    R = 6371.0  # Earth radius in kilometers
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat / 2) ** 2 +
         math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) *
         math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def get_restaurants_in_proximity(lat: float, lng: float, radius_km: float):
    """Retrieve active restaurants within radius_km ordered by distance.
    
    Uses PostGIS/GeoDjango ORM in production and fallback Haversine calculations in development.
    """
    if GIS_ENABLED:
        point = Point(lng, lat, srid=4326)
        return RestaurantProfile.objects.annotate(
            distance=Distance('location', point)
        ).filter(
            distance__lte=D(km=radius_km),
            is_active=True
        ).order_by('distance')
    else:
        # Development in-memory fallback
        restaurants = list(RestaurantProfile.objects.filter(is_active=True))
        results = []
        for r in restaurants:
            # location.y is latitude, location.x is longitude
            dist = calculate_haversine_distance(lat, lng, r.location.y, r.location.x)
            if dist <= radius_km:
                r.distance = dist
                results.append(r)
        results.sort(key=lambda x: x.distance)
        return results
