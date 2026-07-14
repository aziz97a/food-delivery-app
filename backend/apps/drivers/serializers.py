from rest_framework import serializers
from apps.restaurants.serializers import LocationSerializerField
from .models import DriverProfile


class DriverProfileSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source='user.username', read_only=True)
    current_location = LocationSerializerField(required=False, allow_null=True)

    class Meta:
        model = DriverProfile
        fields = [
            'id', 'user', 'username', 'vehicle_type', 'license_plate',
            'is_available', 'is_approved', 'current_location', 'last_location_update',
            'total_deliveries', 'avg_rating', 'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'user', 'username', 'is_approved', 'last_location_update',
            'total_deliveries', 'avg_rating', 'created_at', 'updated_at'
        ]
