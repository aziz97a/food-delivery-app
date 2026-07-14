from rest_framework import serializers
from common.sanitizers import SanitizedCharField

from apps.restaurants.serializers import LocationSerializerField, MenuItemSerializer
from .models import Order, OrderItem


class CartAddSerializer(serializers.Serializer):
    """Serializer to validate input when adding items to the Redis cart."""
    menu_item_id = serializers.IntegerField(help_text="ID of the MenuItem to add.")
    quantity = serializers.IntegerField(default=1, min_value=1, help_text="Quantity of items to add.")
    options = serializers.ListField(
        child=serializers.DictField(),
        required=False,
        default=list,
        help_text="Custom selected options, e.g., [{'name': 'Size', 'choice': {'label': 'Large', 'extra_price': 2.00}}]"
    )


class CartUpdateSerializer(serializers.Serializer):
    """Serializer to validate quantity updates for a cart item."""
    quantity = serializers.IntegerField(min_value=1, help_text="New quantity of the cart item.")


class OrderCreateSerializer(serializers.Serializer):
    """Serializer to validate input when placing a new order from the cart."""
    delivery_address = SanitizedCharField(max_length=500)
    delivery_location = LocationSerializerField()
    notes = SanitizedCharField(max_length=1000, required=False, allow_blank=True, default='')
    coupon_code = serializers.CharField(max_length=50, required=False, allow_blank=True, default=None)


class OrderItemSerializer(serializers.ModelSerializer):
    """Serializer for OrderItem listing nested under Order details."""
    menu_item = MenuItemSerializer(read_only=True)

    class Meta:
        model = OrderItem
        fields = ('id', 'menu_item', 'quantity', 'unit_price', 'options')


class OrderSerializer(serializers.ModelSerializer):
    """Serializer representing Order details with nested items and coordinates."""
    items = OrderItemSerializer(many=True, read_only=True)
    delivery_location = LocationSerializerField()
    customer_username = serializers.CharField(source='customer.username', read_only=True)
    restaurant_name = serializers.CharField(source='restaurant.name', read_only=True)
    driver_username = serializers.CharField(source='driver.user.username', read_only=True, default=None)

    class Meta:
        model = Order
        fields = (
            'id', 'customer', 'customer_username', 'restaurant', 'restaurant_name',
            'driver', 'driver_username', 'status', 'delivery_address', 'delivery_location',
            'subtotal', 'delivery_fee', 'total', 'notes', 'estimated_delivery', 'items', 'created_at'
        )
        read_only_fields = (
            'id', 'customer', 'restaurant', 'driver', 'status', 'subtotal',
            'delivery_fee', 'total', 'estimated_delivery', 'items', 'created_at'
        )


class OrderStatusUpdateSerializer(serializers.Serializer):
    """Serializer for patching the status of an order."""
    status = serializers.ChoiceField(choices=Order.Status.choices)
