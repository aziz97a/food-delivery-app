import re
from django.conf import settings
from django.db import models

# Detect if GIS is enabled in INSTALLED_APPS
GIS_ENABLED = 'django.contrib.gis' in settings.INSTALLED_APPS

if GIS_ENABLED:
    try:
        from django.contrib.gis.db.models import PointField as BasePointField
        from django.contrib.gis.geos import Point

        class LocationField(BasePointField):
            """Wrapper around GeoDjango's PointField for production."""
            pass

    except Exception:
        # Fallback to Mock if loading fails (e.g. library missing on local Win)
        GIS_ENABLED = False

if not GIS_ENABLED:
    class MockPoint:
        """A simple mock for GEOS Point class to avoid GDAL dependency in dev."""
        def __init__(self, x, y=None, srid=4326):
            if y is None:
                # Handle iterable/tuple coordinates (longitude, latitude)
                self.x = float(x[0])
                self.y = float(x[1])
            else:
                self.x = float(x)  # longitude
                self.y = float(y)  # latitude
            self.srid = srid

        @property
        def coords(self):
            return (self.x, self.y)

        def __str__(self):
            return f"SRID={self.srid};POINT ({self.x} {self.y})"

        def __repr__(self):
            return f"<MockPoint({self.x}, {self.y})>"

        def __eq__(self, other):
            if not isinstance(other, MockPoint):
                return False
            return self.x == other.x and self.y == other.y

    class LocationField(models.CharField):
        """Fallback location field that behaves like a CharField but returns MockPoint.
        
        Stores coordinates as a WKT string format: SRID=4326;POINT (lng lat)
        """
        def __init__(self, *args, **kwargs):
            kwargs.setdefault('max_length', 100)
            kwargs.setdefault('default', 'SRID=4326;POINT (0 0)')
            super().__init__(*args, **kwargs)

        def from_db_value(self, value, expression, connection):
            if value is None:
                return value
            return self.to_python(value)

        def to_python(self, value):
            if isinstance(value, MockPoint):
                return value
            if value is None:
                return value

            # Parse WKT e.g. "SRID=4326;POINT (32.49 37.87)" or "POINT (32.49 37.87)"
            pattern = r'(?:SRID=(\d+);)?POINT\s*\(\s*([-\d.]+)\s+([-\d.]+)\s*\)'
            match = re.match(pattern, str(value), re.IGNORECASE)
            if match:
                srid = int(match.group(1)) if match.group(1) else 4326
                lng = float(match.group(2))
                lat = float(match.group(3))
                return MockPoint(lng, lat, srid=srid)

            return MockPoint(0, 0)

        def get_prep_value(self, value):
            if value is None:
                return value
            if isinstance(value, MockPoint):
                return str(value)
            if isinstance(value, (list, tuple)) and len(value) == 2:
                # Assuming (longitude, latitude)
                return f"SRID=4326;POINT ({value[0]} {value[1]})"
            if isinstance(value, str):
                return value
            return "SRID=4326;POINT (0 0)"
            
        def value_to_string(self, obj):
            val = self.value_from_object(obj)
            return str(val) if val else ''
            
    # Export Point as MockPoint for codebase compatibility
    Point = MockPoint
