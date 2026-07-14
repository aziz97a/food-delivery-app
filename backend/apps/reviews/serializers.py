from rest_framework import serializers
from common.sanitizers import SanitizedTextField
from .models import Review


class ReviewSerializer(serializers.ModelSerializer):
    customer_username = serializers.CharField(source='customer.username', read_only=True)
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)
    driver_name = serializers.CharField(source='driver.user.username', read_only=True, default=None)
    comment = SanitizedTextField(required=False, allow_blank=True, default='')

    class Meta:
        model = Review
        fields = [
            'id', 'order', 'customer', 'customer_username',
            'restaurant', 'restaurant_name', 'driver', 'driver_name',
            'food_rating', 'delivery_rating', 'comment',
            'created_at', 'updated_at'
        ]
        read_only_fields = [
            'id', 'customer', 'restaurant', 'driver',
            'customer_username', 'restaurant_name', 'driver_name',
            'created_at', 'updated_at'
        ]

    def validate(self, attrs):
        food_rating = attrs.get('food_rating')
        delivery_rating = attrs.get('delivery_rating')

        if food_rating is not None and not (1 <= food_rating <= 5):
            raise serializers.ValidationError({'food_rating': "food_rating must be between 1 and 5."})

        if delivery_rating is not None and not (1 <= delivery_rating <= 5):
            raise serializers.ValidationError({'delivery_rating': "delivery_rating must be between 1 and 5."})

        return attrs
