from rest_framework import serializers
from .models import Coupon, CouponUsage, RestaurantOffer


class CouponSerializer(serializers.ModelSerializer):
    usages_count = serializers.IntegerField(source='usages.count', read_only=True)

    class Meta:
        model = Coupon
        fields = [
            'id', 'code', 'discount_type', 'discount_value',
            'min_order_value', 'max_discount_cap', 'usage_limit',
            'per_user_limit', 'valid_from', 'valid_until', 'is_active',
            'restaurant', 'applicable_items', 'first_order_only',
            'created_by', 'usages_count', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_by', 'usages_count', 'created_at', 'updated_at']


class CouponCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = [
            'id', 'code', 'discount_type', 'discount_value',
            'min_order_value', 'max_discount_cap', 'usage_limit',
            'per_user_limit', 'valid_from', 'valid_until', 'is_active',
            'restaurant', 'applicable_items', 'first_order_only'
        ]
        read_only_fields = ['id']

    def validate(self, attrs):
        attrs['code'] = attrs['code'].strip().upper()
        
        valid_from = attrs.get('valid_from')
        valid_until = attrs.get('valid_until')
        if valid_from and valid_until and valid_from >= valid_until:
            raise serializers.ValidationError({'valid_until': "valid_until must be after valid_from."})
            
        return attrs


class CouponValidateSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=30)
    restaurant_id = serializers.IntegerField(required=False, allow_null=True)
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, required=False, allow_null=True)


class RestaurantOfferSerializer(serializers.ModelSerializer):
    class Meta:
        model = RestaurantOffer
        fields = [
            'id', 'restaurant', 'offer_type', 'title', 'description',
            'config', 'valid_from', 'valid_until', 'is_active',
            'display_badge', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
