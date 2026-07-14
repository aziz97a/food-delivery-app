from decimal import Decimal
from django.db import models
from django.db.models import Sum, Count
from django.utils import timezone
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import generics, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.exceptions import APIException

from common.permissions import IsAdmin, IsRestaurant, IsRestaurantOwner
from .models import Coupon, CouponUsage, RestaurantOffer
from .serializers import (
    CouponSerializer,
    CouponCreateSerializer,
    CouponValidateSerializer,
    RestaurantOfferSerializer
)
from .services import validate_coupon, apply_coupon


class CouponValidationError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST

    def __init__(self, detail, code):
        self.detail = detail
        self.default_code = code
        super().__init__(detail, code)


class CouponValidateView(APIView):
    permission_classes = [IsAuthenticated]

    @method_decorator(ratelimit(key='user', rate='10/m', method='POST', block=True))
    def post(self, request):
        serializer = CouponValidateSerializer(data=request.data)
        if not serializer.is_valid():
            return Response({
                'status': 'error',
                'code': 'VALIDATION_ERROR',
                'message': 'Invalid input data.',
                'details': serializer.errors
            }, status=status.HTTP_400_BAD_REQUEST)

        code = serializer.validated_data['code']
        restaurant_id = serializer.validated_data.get('restaurant_id')
        subtotal = serializer.validated_data.get('subtotal')

        # Fallback to active cart if fields not fully supplied
        if subtotal is None or restaurant_id is None:
            from apps.orders.cart import CartService
            cart_service = CartService()
            cart = cart_service.get_cart(request.user.id)
            
            if subtotal is None:
                subtotal = cart_service.calculate_subtotal(request.user.id)
            if restaurant_id is None:
                restaurant_id = cart.get('restaurant_id')

        from apps.restaurants.models import RestaurantProfile
        restaurant = None
        if restaurant_id:
            try:
                restaurant = RestaurantProfile.objects.get(id=restaurant_id)
            except RestaurantProfile.DoesNotExist:
                pass

        cart_wrapper = {
            'subtotal': subtotal or Decimal('0.00'),
            'restaurant': restaurant,
        }

        coupon, error_code = validate_coupon(code, request.user, cart_wrapper)
        if error_code:
            raise CouponValidationError(f"Coupon validation failed: {error_code}", error_code)

        # Apply coupon (default delivery fee to 0.00 for preview if not specified)
        delivery_fee = Decimal('0.00')
        result = apply_coupon(coupon, subtotal or Decimal('0.00'), delivery_fee)

        return Response({
            'status': 'success',
            'data': {
                'valid': True,
                'coupon': CouponSerializer(coupon).data,
                'discount': str(result['discount']),
                'new_total': str(result['new_total']),
                'delivery_fee': str(result['delivery_fee'])
            }
        })


class AdminCouponCreateView(generics.CreateAPIView):
    permission_classes = [IsAdmin]
    serializer_class = CouponCreateSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        return Response({
            'status': 'success',
            'data': response.data
        }, status=status.HTTP_201_CREATED)


class RestaurantCouponListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsRestaurant]

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return CouponCreateSerializer
        return CouponSerializer

    def get_queryset(self):
        return Coupon.objects.filter(
            restaurant=self.request.user.restaurant_profile
        ).select_related('restaurant', 'created_by')

    def perform_create(self, serializer):
        restaurant_profile = self.request.user.restaurant_profile
        serializer.save(
            created_by=self.request.user,
            restaurant=restaurant_profile
        )

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        return Response({
            'status': 'success',
            'data': response.data
        }, status=status.HTTP_201_CREATED)


class RestaurantCouponDetailView(generics.UpdateAPIView):
    permission_classes = [IsRestaurant, IsRestaurantOwner]
    serializer_class = CouponSerializer
    queryset = Coupon.objects.all()

    def update(self, request, *args, **kwargs):
        kwargs['partial'] = True
        response = super().update(request, *args, **kwargs)
        return Response({
            'status': 'success',
            'data': response.data
        })


class RestaurantOfferCreateView(generics.CreateAPIView):
    permission_classes = [IsRestaurant]
    serializer_class = RestaurantOfferSerializer

    def perform_create(self, serializer):
        serializer.save(restaurant=self.request.user.restaurant_profile)

    def create(self, request, *args, **kwargs):
        response = super().create(request, *args, **kwargs)
        return Response({
            'status': 'success',
            'data': response.data
        }, status=status.HTTP_201_CREATED)


class RestaurantOffersPublicListView(generics.ListAPIView):
    permission_classes = []  # No authentication required
    serializer_class = RestaurantOfferSerializer

    def get_queryset(self):
        restaurant_id = self.kwargs.get('id')
        now = timezone.now()
        return RestaurantOffer.objects.filter(
            restaurant_id=restaurant_id,
            is_active=True,
            valid_from__lte=now
        ).filter(
            models.Q(valid_until__isnull=True) | models.Q(valid_until__gte=now)
        )

    def list(self, request, *args, **kwargs):
        queryset = self.get_queryset()
        serializer = self.get_serializer(queryset, many=True)
        return Response({
            'status': 'success',
            'data': serializer.data
        })


class AdminPromotionsStatsView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        total_coupons = Coupon.objects.count()
        active_coupons = Coupon.objects.filter(is_active=True).count()
        total_usages = CouponUsage.objects.count()
        total_discount_applied = CouponUsage.objects.aggregate(total=Sum('discount_applied'))['total'] or Decimal('0.00')

        coupon_stats = Coupon.objects.annotate(
            usage_count=Count('usages'),
            total_discount=Sum('usages__discount_applied')
        ).values('id', 'code', 'discount_type', 'usage_count', 'total_discount')

        return Response({
            'status': 'success',
            'data': {
                'total_coupons': total_coupons,
                'active_coupons': active_coupons,
                'total_usages': total_usages,
                'total_discount_applied': str(total_discount_applied),
                'coupons': list(coupon_stats)
            }
        })
