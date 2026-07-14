from rest_framework import serializers
from common.sanitizers import SanitizedCharField

from common.fields import GIS_ENABLED
from .models import RestaurantProfile, MenuCategory, MenuItem, MenuItemOption

# Import appropriate Point representation
if GIS_ENABLED:
    from django.contrib.gis.geos import Point
else:
    from common.fields import Point


class LocationSerializerField(serializers.Field):
    """Field to serialize/deserialize Point objects to/from {'lat': Y, 'lng': X}."""
    
    def to_representation(self, value):
        if value is None:
            return None
        return {
            'lat': value.y,
            'lng': value.x
        }

    def to_internal_value(self, data):
        if not isinstance(data, dict):
            raise serializers.ValidationError('Location must be an object containing "lat" and "lng".')
        try:
            lat = float(data['lat'])
            lng = float(data['lng'])
            if not (-90 <= lat <= 90):
                raise serializers.ValidationError('Latitude must be between -90 and 90.')
            if not (-180 <= lng <= 180):
                raise serializers.ValidationError('Longitude must be between -180 and 180.')
            return Point(lng, lat)  # Point(x, y) matches Point(lng, lat)
        except (KeyError, ValueError, TypeError):
            raise serializers.ValidationError('Location must contain valid coordinates: {"lat": float, "lng": float}.')


class MenuItemOptionSerializer(serializers.ModelSerializer):
    """Serializer for customizing menu item options."""
    
    class Meta:
        model = MenuItemOption
        fields = ('id', 'name', 'choices')

    def validate_choices(self, value):
        if not isinstance(value, list):
            raise serializers.ValidationError("Choices must be a list of options.")
        for choice in value:
            if not isinstance(choice, dict) or 'label' not in choice or 'extra_price' not in choice:
                raise serializers.ValidationError("Each choice must be an object with 'label' and 'extra_price'.")
        return value


class MenuItemSerializer(serializers.ModelSerializer):
    """Serializer for menu items including their custom options."""
    options = MenuItemOptionSerializer(many=True, read_only=True)

    class Meta:
        model = MenuItem
        fields = ('id', 'restaurant', 'category', 'name', 'description', 'price',
                  'image', 'is_available', 'prep_minutes', 'options')
        read_only_fields = ('id', 'restaurant')


class MenuCategorySerializer(serializers.ModelSerializer):
    """Serializer for menu categories including menu items."""
    items = MenuItemSerializer(many=True, read_only=True)

    class Meta:
        model = MenuCategory
        fields = ('id', 'restaurant', 'name', 'sort_order', 'items')
        read_only_fields = ('id', 'restaurant')


class RestaurantProfileSerializer(serializers.ModelSerializer):
    """Serializer for restaurant profiles with nested location handling."""
    location = LocationSerializerField()
    name = SanitizedCharField(max_length=255)
    description = SanitizedCharField(max_length=2000, required=False, allow_blank=True, default='')
    address = SanitizedCharField(max_length=500, required=False, allow_blank=True, default='')

    class Meta:
        model = RestaurantProfile
        fields = ('id', 'user', 'name', 'description', 'location', 'address',
                  'cuisine_types', 'opens_at', 'closes_at', 'avg_rating', 'is_active')
        read_only_fields = ('id', 'user', 'avg_rating')
