from django.db import transaction
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.permissions import IsCustomer, IsRestaurant, IsDriver, IsRestaurantOwner
from common.pagination import StandardPagination
from common.utils import success_response, error_response
from .cart import CartService, CartRestaurantMismatch
from .models import Order, OrderItem
from .serializers import (
    CartAddSerializer,
    CartUpdateSerializer,
    OrderCreateSerializer,
    OrderSerializer,
    OrderStatusUpdateSerializer,
)
from .services import create_order, transition_order


# --- Cart Views ---

class CartView(APIView):
    """GET/DELETE /api/v1/cart/ — Manage the customer's cart in Redis."""
    permission_classes = [IsAuthenticated, IsCustomer]

    def get(self, request):
        cart_service = CartService()
        cart = cart_service.get_cart(request.user.id)
        subtotal = cart_service.calculate_subtotal(request.user.id)
        cart['subtotal'] = str(subtotal)
        return success_response(cart)

    def delete(self, request):
        cart_service = CartService()
        cart_service.clear(request.user.id)
        return success_response({'message': 'Cart cleared successfully.'})


class CartItemListCreateView(APIView):
    """POST /api/v1/cart/items/ — Add an item to the cart."""
    permission_classes = [IsAuthenticated, IsCustomer]

    def post(self, request):
        serializer = CartAddSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid cart item data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart_service = CartService()
        try:
            cart = cart_service.add_item(
                user_id=request.user.id,
                menu_item_id=serializer.validated_data['menu_item_id'],
                quantity=serializer.validated_data['quantity'],
                options=serializer.validated_data['options']
            )
            subtotal = cart_service.calculate_subtotal(request.user.id)
            cart['subtotal'] = str(subtotal)
            return success_response(cart, status=status.HTTP_201_CREATED)
        except CartRestaurantMismatch as e:
            return error_response(
                code=e.default_code,
                message=str(e.detail),
                status=e.status_code,
            )
        except ValueError as e:
            return error_response(
                code='INVALID_ITEM',
                message=str(e),
                status=status.HTTP_400_BAD_REQUEST,
            )


class CartItemDetailView(APIView):
    """PATCH/DELETE /api/v1/cart/items/{id}/ — Update quantity or remove item from cart."""
    permission_classes = [IsAuthenticated, IsCustomer]

    def patch(self, request, pk):
        serializer = CartUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid update data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart_service = CartService()
        cart = cart_service.update_item(request.user.id, pk, serializer.validated_data['quantity'])
        subtotal = cart_service.calculate_subtotal(request.user.id)
        cart['subtotal'] = str(subtotal)
        return success_response(cart)

    def delete(self, request, pk):
        cart_service = CartService()
        cart = cart_service.remove_item(request.user.id, pk)
        subtotal = cart_service.calculate_subtotal(request.user.id)
        cart['subtotal'] = str(subtotal)
        return success_response(cart)


# --- Order Views ---

class OrderListCreateView(APIView):
    """GET/POST /api/v1/orders/ — Customer checkout and order history."""
    permission_classes = [IsAuthenticated, IsCustomer]

    def get(self, request):
        orders = Order.objects.filter(customer=request.user).prefetch_related('items__menu_item')
        paginator = StandardPagination()
        page = paginator.paginate_queryset(orders, request, view=self)
        if page is not None:
            serializer = OrderSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = OrderSerializer(orders, many=True)
        return success_response(serializer.data)

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request):
        serializer = OrderCreateSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid checkout data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            order = create_order(
                customer=request.user,
                delivery_address=serializer.validated_data['delivery_address'],
                delivery_location=serializer.validated_data['delivery_location'],
                coupon_code=serializer.validated_data.get('coupon_code')
            )
            return success_response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)
        except DjangoValidationError as e:
            return error_response(
                code='CHECKOUT_FAILED',
                message='Failed to place the order.',
                details=e.message_dict if hasattr(e, 'message_dict') else str(e),
                status=status.HTTP_400_BAD_REQUEST,
            )


class OrderDetailView(APIView):
    """GET /api/v1/orders/{id}/ — Detailed order summary (customer, restaurant, or driver)."""
    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        try:
            order = Order.objects.select_related(
                'restaurant__user', 'customer', 'driver__user'
            ).prefetch_related('items__menu_item').get(pk=pk)
        except Order.DoesNotExist:
            return error_response(
                code='ORDER_NOT_FOUND',
                message='Order not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        # Ownership checks: check if requesting user is the customer, restaurant owner, or driver
        is_owner = False
        if order.customer == request.user:
            is_owner = True
        elif order.restaurant.user == request.user:
            is_owner = True
        elif order.driver and order.driver.user == request.user:
            is_owner = True

        if not is_owner:
            return error_response(
                code='PERMISSION_DENIED',
                message='You do not have permission to view this order.',
                status=status.HTTP_403_FORBIDDEN,
            )

        return success_response(OrderSerializer(order).data)


class OrderCancelView(APIView):
    """POST /api/v1/orders/{id}/cancel/ — Cancel pending orders (customer or restaurant)."""
    permission_classes = [IsAuthenticated]

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request, pk):
        try:
            order = Order.objects.select_related(
                'restaurant__user', 'customer', 'driver'
            ).get(pk=pk)
        except Order.DoesNotExist:
            return error_response(
                code='ORDER_NOT_FOUND',
                message='Order not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            transition_order(order, Order.Status.CANCELLED, actor=request.user)
            return success_response(OrderSerializer(order).data)
        except DjangoValidationError as e:
            return error_response(
                code='CANCEL_FAILED',
                message='Could not cancel order.',
                details=str(e),
                status=status.HTTP_400_BAD_REQUEST,
            )


# --- Restaurant Dashboard Views ---

class RestaurantOrderListView(APIView):
    """GET /api/v1/restaurant/orders/ — Incoming orders list for restaurants."""
    permission_classes = [IsAuthenticated, IsRestaurant]

    def get(self, request):
        try:
            profile = request.user.restaurant_profile
        except AttributeError:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Restaurant profile not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        orders = Order.objects.filter(restaurant=profile).prefetch_related('items__menu_item')
        paginator = StandardPagination()
        page = paginator.paginate_queryset(orders, request, view=self)
        if page is not None:
            serializer = OrderSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = OrderSerializer(orders, many=True)
        return success_response(serializer.data)


class RestaurantOrderStatusView(APIView):
    """PATCH /api/v1/restaurant/orders/{id}/status/ — Update status (accept, preparing, ready)."""
    permission_classes = [IsAuthenticated, IsRestaurant, IsRestaurantOwner]

    def patch(self, request, pk):
        try:
            order = Order.objects.select_related(
                'restaurant__user', 'customer'
            ).get(pk=pk)
        except Order.DoesNotExist:
            return error_response(
                code='ORDER_NOT_FOUND',
                message='Order not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        self.check_object_permissions(request, order)

        serializer = OrderStatusUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid status update.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            transition_order(order, serializer.validated_data['status'], actor=request.user)
            return success_response(OrderSerializer(order).data)
        except DjangoValidationError as e:
            return error_response(
                code='TRANSITION_FAILED',
                message='Could not transition order status.',
                details=str(e),
                status=status.HTTP_400_BAD_REQUEST,
            )


# --- Driver Dashboard Views ---

class DriverOrderAvailableListView(APIView):
    """GET /api/v1/driver/orders/available/ — See nearby ready orders to pick up."""
    permission_classes = [IsAuthenticated, IsDriver]

    def get(self, request):
        # Driver looks up ready orders that haven't been assigned/accepted yet
        orders = Order.objects.filter(
            status=Order.Status.READY, driver=None
        ).select_related('restaurant__user', 'customer')
        paginator = StandardPagination()
        page = paginator.paginate_queryset(orders, request, view=self)
        if page is not None:
            serializer = OrderSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = OrderSerializer(orders, many=True)
        return success_response(serializer.data)


class DriverOrderAcceptView(APIView):
    """POST /api/v1/driver/orders/{id}/accept/ — Accept a delivery assignment."""
    permission_classes = [IsAuthenticated, IsDriver]

    def post(self, request, pk):
        # Enforce that driver profile exists
        try:
            driver_profile = request.user.driver_profile
        except AttributeError:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Driver profile not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        with transaction.atomic():
            try:
                order = Order.objects.select_for_update().select_related(
                    'restaurant__user', 'customer'
                ).get(pk=pk)
            except Order.DoesNotExist:
                return error_response(
                    code='ORDER_NOT_FOUND',
                    message='Order not found.',
                    status=status.HTTP_404_NOT_FOUND,
                )

            if order.status != Order.Status.READY:
                return error_response(
                    code='ORDER_NOT_READY',
                    message='This order is not ready for pickup.',
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if order.driver is not None:
                return error_response(
                    code='ORDER_ALREADY_ACCEPTED',
                    message='This order has already been accepted by another driver.',
                    status=status.HTTP_409_CONFLICT,
                )

            order.driver = driver_profile
            order.save(update_fields=['driver', 'updated_at'])

        return success_response(OrderSerializer(order).data)


class DriverOrderStatusView(APIView):
    """PATCH /api/v1/driver/orders/{id}/status/ — Update delivery status (picked_up, delivered)."""
    permission_classes = [IsAuthenticated, IsDriver]

    def patch(self, request, pk):
        try:
            order = Order.objects.select_related(
                'restaurant__user', 'customer', 'driver'
            ).get(pk=pk)
        except Order.DoesNotExist:
            return error_response(
                code='ORDER_NOT_FOUND',
                message='Order not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        # Verify driver owns the order assignment
        try:
            driver_profile = request.user.driver_profile
        except AttributeError:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Driver profile not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        if order.driver != driver_profile:
            return error_response(
                code='PERMISSION_DENIED',
                message='You are not the assigned driver for this order.',
                status=status.HTTP_403_FORBIDDEN,
            )

        serializer = OrderStatusUpdateSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid status update.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            transition_order(order, serializer.validated_data['status'], actor=request.user)
            return success_response(OrderSerializer(order).data)
        except DjangoValidationError as e:
            return error_response(
                code='TRANSITION_FAILED',
                message='Could not transition order status.',
                details=str(e),
                status=status.HTTP_400_BAD_REQUEST,
            )
