from django.core.exceptions import ValidationError
from rest_framework import generics, status, serializers
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from common.permissions import IsCustomer
from .models import Review
from .serializers import ReviewSerializer
from .services import create_review


class CreateReviewView(APIView):
    permission_classes = [IsAuthenticated, IsCustomer]

    def post(self, request, id):
        # Merge order id into request payload for serializer validation
        data = {**request.data, 'order': id}
        serializer = ReviewSerializer(data=data)
        if not serializer.is_valid():
            return Response({
                'status': 'error',
                'code': 'VALIDATION_ERROR',
                'message': 'Invalid review input data.',
                'details': serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        try:
            review = create_review(
                order_id=id,
                customer=request.user,
                food_rating=serializer.validated_data['food_rating'],
                delivery_rating=serializer.validated_data.get('delivery_rating'),
                comment=serializer.validated_data.get('comment', '')
            )
            return Response({
                'status': 'success',
                'data': ReviewSerializer(review).data
            }, status=status.HTTP_201_CREATED)
        except ValidationError as e:
            raise serializers.ValidationError(e.message_dict if hasattr(e, 'message_dict') else str(e))


class RestaurantReviewsListView(generics.ListAPIView):
    permission_classes = []  # Allow public access
    serializer_class = ReviewSerializer

    def get_queryset(self):
        restaurant_id = self.kwargs.get('id')
        return Review.objects.filter(restaurant_id=restaurant_id).select_related('customer', 'restaurant', 'driver')
