from rest_framework import serializers
from apps.orders.models import Order
from .models import Payment


class PaymentInitiateSerializer(serializers.Serializer):
    """Validates the input parameters needed to initiate a payment intent."""
    
    order_id = serializers.IntegerField(required=True)
    provider = serializers.ChoiceField(choices=Payment.Provider.choices, required=True)

    def validate(self, attrs):
        request = self.context.get('request')
        if not request or not request.user:
            raise serializers.ValidationError("Authentication credentials were not provided.")

        try:
            order = Order.objects.get(id=attrs['order_id'])
        except Order.DoesNotExist:
            raise serializers.ValidationError({'order_id': "Order not found."})

        # Ensure order belongs to current user
        if order.customer != request.user:
            raise serializers.ValidationError({'order_id': "You do not have permission to pay for this order."})

        # Ensure order is in pending status
        if order.status != Order.Status.PENDING:
            raise serializers.ValidationError({'order_id': f"Cannot pay for an order in {order.status} state."})

        # Save order instance to attrs so view can access it without querying again
        attrs['order'] = order
        return attrs


class PaymentSerializer(serializers.ModelSerializer):
    """Serializer representing the status of a Payment."""

    class Meta:
        model = Payment
        fields = [
            'id',
            'order',
            'provider',
            'provider_ref',
            'amount',
            'status',
            'paid_at',
            'created_at',
            'updated_at'
        ]
        read_only_fields = fields
