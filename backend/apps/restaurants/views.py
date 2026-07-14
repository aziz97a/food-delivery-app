from django.db.models import Q
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView

from common.permissions import IsRestaurant, IsRestaurantOwner
from common.pagination import StandardPagination
from common.utils import success_response, error_response
from .models import RestaurantProfile, MenuCategory, MenuItem, MenuItemOption
from .serializers import (
    RestaurantProfileSerializer,
    MenuCategorySerializer,
    MenuItemSerializer,
    MenuItemOptionSerializer,
)
from .services import get_restaurants_in_proximity


class RestaurantListView(APIView):
    """GET /api/v1/restaurants/ — List active restaurants with filters."""
    permission_classes = [AllowAny]

    def get(self, request):
        lat = request.query_params.get('lat')
        lng = request.query_params.get('lng')
        radius = request.query_params.get('radius', 5)
        cuisine = request.query_params.get('cuisine')
        search = request.query_params.get('search')

        if lat and lng:
            try:
                lat = float(lat)
                lng = float(lng)
                radius = float(radius)
                restaurants = get_restaurants_in_proximity(lat, lng, radius)
            except ValueError:
                return error_response(
                    code='INVALID_COORDINATES',
                    message='Latitude, longitude, and radius must be valid numbers.',
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            restaurants = RestaurantProfile.objects.filter(is_active=True).select_related('user').order_by('id')

        is_list = isinstance(restaurants, list)

        # Apply cuisine filter
        if cuisine:
            if is_list:
                restaurants = [
                    r for r in restaurants
                    if any(cuisine.lower() == c.lower() for c in r.cuisine_types)
                ]
            else:
                restaurants = restaurants.filter(cuisine_types__contains=[cuisine])

        # Apply text search
        if search:
            if is_list:
                restaurants = [
                    r for r in restaurants
                    if search.lower() in r.name.lower() or search.lower() in r.description.lower()
                ]
            else:
                restaurants = restaurants.filter(
                    Q(name__icontains=search) | Q(description__icontains=search)
                )

        # Paginate results
        paginator = StandardPagination()
        page = paginator.paginate_queryset(restaurants, request, view=self)
        if page is not None:
            serializer = RestaurantProfileSerializer(page, many=True)
            return paginator.get_paginated_response(serializer.data)

        serializer = RestaurantProfileSerializer(restaurants, many=True)
        return success_response(serializer.data)


class RestaurantDetailView(APIView):
    """GET /api/v1/restaurants/{id}/ — Retrieve specific restaurant details."""
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            restaurant = RestaurantProfile.objects.select_related('user').get(pk=pk, is_active=True)
            serializer = RestaurantProfileSerializer(restaurant)
            return success_response(serializer.data)
        except RestaurantProfile.DoesNotExist:
            return error_response(
                code='RESTAURANT_NOT_FOUND',
                message='Restaurant profile not found.',
                status=status.HTTP_404_NOT_FOUND,
            )


class RestaurantMenuView(APIView):
    """GET /api/v1/restaurants/{id}/menu/ — Retrieve full menu of a restaurant."""
    permission_classes = [AllowAny]

    def get(self, request, pk):
        try:
            restaurant = RestaurantProfile.objects.get(pk=pk, is_active=True)
        except RestaurantProfile.DoesNotExist:
            return error_response(
                code='RESTAURANT_NOT_FOUND',
                message='Restaurant profile not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        categories = MenuCategory.objects.filter(restaurant=restaurant).prefetch_related('items__options')
        serializer = MenuCategorySerializer(categories, many=True)
        return success_response(serializer.data)


class RestaurantMeView(APIView):
    """GET/PUT/PATCH /api/v1/restaurants/me/ — Manage own restaurant profile."""
    permission_classes = [IsAuthenticated, IsRestaurant]

    def get(self, request):
        try:
            profile = RestaurantProfile.objects.select_related('user').get(user=request.user)
            serializer = RestaurantProfileSerializer(profile)
            return success_response(serializer.data)
        except RestaurantProfile.DoesNotExist:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Restaurant profile has not been created yet.',
                status=status.HTTP_404_NOT_FOUND,
            )

    @method_decorator(ratelimit(key='user', rate='30/m', method='PUT', block=True))
    def put(self, request):
        try:
            profile = RestaurantProfile.objects.select_related('user').get(user=request.user)
            serializer = RestaurantProfileSerializer(profile, data=request.data)
        except RestaurantProfile.DoesNotExist:
            serializer = RestaurantProfileSerializer(data=request.data)

        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid restaurant profile data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(user=request.user)
        return success_response(serializer.data)

    @method_decorator(ratelimit(key='user', rate='30/m', method='PATCH', block=True))
    def patch(self, request):
        try:
            profile = RestaurantProfile.objects.select_related('user').get(user=request.user)
            serializer = RestaurantProfileSerializer(profile, data=request.data, partial=True)
        except RestaurantProfile.DoesNotExist:
            serializer = RestaurantProfileSerializer(data=request.data, partial=True)

        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid restaurant profile data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(user=request.user)
        return success_response(serializer.data)


class MenuCategoryListCreateView(APIView):
    """POST /api/v1/restaurants/me/categories/ — Create a new menu category."""
    permission_classes = [IsAuthenticated, IsRestaurant]

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request):
        try:
            restaurant = RestaurantProfile.objects.get(user=request.user)
        except RestaurantProfile.DoesNotExist:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Please create a restaurant profile first.',
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = MenuCategorySerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid category data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save(restaurant=restaurant)
        return success_response(serializer.data, status=status.HTTP_201_CREATED)


class MenuCategoryDetailView(APIView):
    """PATCH/DELETE /api/v1/restaurants/me/categories/{id}/ — Update/delete category."""
    permission_classes = [IsAuthenticated, IsRestaurant, IsRestaurantOwner]

    def patch(self, request, pk):
        try:
            category = MenuCategory.objects.select_related('restaurant').get(pk=pk)
        except MenuCategory.DoesNotExist:
            return error_response(
                code='CATEGORY_NOT_FOUND',
                message='Menu category not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        self.check_object_permissions(request, category)

        serializer = MenuCategorySerializer(category, data=request.data, partial=True)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid category data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        serializer.save()
        return success_response(serializer.data)

    def delete(self, request, pk):
        try:
            category = MenuCategory.objects.select_related('restaurant').get(pk=pk)
        except MenuCategory.DoesNotExist:
            return error_response(
                code='CATEGORY_NOT_FOUND',
                message='Menu category not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        self.check_object_permissions(request, category)
        category.delete()
        return success_response({'message': 'Menu category deleted successfully.'})


class MenuItemListCreateView(APIView):
    """POST /api/v1/restaurants/me/items/ — Create a new menu item."""
    permission_classes = [IsAuthenticated, IsRestaurant]

    @method_decorator(ratelimit(key='user', rate='30/m', method='POST', block=True))
    def post(self, request):
        try:
            restaurant = RestaurantProfile.objects.get(user=request.user)
        except RestaurantProfile.DoesNotExist:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Please create a restaurant profile first.',
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = MenuItemSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid menu item data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate category ownership
        category_id = request.data.get('category')
        try:
            category = MenuCategory.objects.get(pk=category_id, restaurant=restaurant)
        except MenuCategory.DoesNotExist:
            return error_response(
                code='INVALID_CATEGORY',
                message='Category does not exist or does not belong to your restaurant.',
                status=status.HTTP_400_BAD_REQUEST,
            )

        menu_item = serializer.save(restaurant=restaurant, category=category)
        
        # Handle options if provided in nested request
        options_data = request.data.get('options', [])
        if isinstance(options_data, list) and options_data:
            for option_data in options_data:
                option_serializer = MenuItemOptionSerializer(data=option_data)
                if option_serializer.is_valid():
                    option_serializer.save(item=menu_item)

        return success_response(serializer.data, status=status.HTTP_201_CREATED)


class MenuItemDetailView(APIView):
    """PATCH/DELETE /api/v1/restaurants/me/items/{id}/ — Update/delete menu item."""
    permission_classes = [IsAuthenticated, IsRestaurant, IsRestaurantOwner]

    def patch(self, request, pk):
        try:
            item = MenuItem.objects.select_related('category', 'restaurant').get(pk=pk)
        except MenuItem.DoesNotExist:
            return error_response(
                code='ITEM_NOT_FOUND',
                message='Menu item not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        self.check_object_permissions(request, item)

        serializer = MenuItemSerializer(item, data=request.data, partial=True)
        if not serializer.is_valid():
            return error_response(
                code='VALIDATION_ERROR',
                message='Invalid menu item data.',
                details=serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate category if changed
        category_id = request.data.get('category')
        if category_id:
            try:
                category = MenuCategory.objects.get(pk=category_id, restaurant=item.restaurant)
                serializer.save(category=category)
            except MenuCategory.DoesNotExist:
                return error_response(
                    code='INVALID_CATEGORY',
                    message='Category does not belong to your restaurant.',
                    status=status.HTTP_400_BAD_REQUEST,
                )
        else:
            serializer.save()

        # Handle options updates if provided in body
        options_data = request.data.get('options', [])
        if isinstance(options_data, list) and options_data:
            # Delete existing options first for simplicity
            item.options.all().delete()
            for option_data in options_data:
                option_serializer = MenuItemOptionSerializer(data=option_data)
                if option_serializer.is_valid():
                    option_serializer.save(item=item)

        # Re-fetch item to reflect option changes
        item.refresh_from_db()
        return success_response(MenuItemSerializer(item).data)

    def delete(self, request, pk):
        try:
            item = MenuItem.objects.select_related('category', 'restaurant').get(pk=pk)
        except MenuItem.DoesNotExist:
            return error_response(
                code='ITEM_NOT_FOUND',
                message='Menu item not found.',
                status=status.HTTP_404_NOT_FOUND,
            )

        self.check_object_permissions(request, item)
        item.delete()
        return success_response({'message': 'Menu item deleted successfully.'})


class MenuItemTranslationsView(APIView):
    """GET /api/v1/restaurants/me/items/{id}/translations/ — Retrieve all language versions for a menu item."""
    permission_classes = [IsAuthenticated, IsRestaurant, IsRestaurantOwner]

    def get(self, request, pk):
        try:
            item = MenuItem.objects.get(pk=pk)
        except MenuItem.DoesNotExist:
            return error_response(
                code='ITEM_NOT_FOUND',
                message='Menu item not found.',
                status=status.HTTP_404_NOT_FOUND,
            )
        self.check_object_permissions(request, item)

        return success_response({
            'name': {
                'en': item.name_en,
                'tr': item.name_tr,
                'ar': item.name_ar,
            },
            'description': {
                'en': item.description_en,
                'tr': item.description_tr,
                'ar': item.description_ar,
            }
        })


class RestaurantTranslationStatusView(APIView):
    """GET /api/v1/restaurants/me/translations/status/ — Check translation completeness status."""
    permission_classes = [IsAuthenticated, IsRestaurant]

    def get(self, request):
        try:
            profile = RestaurantProfile.objects.get(user=request.user)
        except RestaurantProfile.DoesNotExist:
            return error_response(
                code='PROFILE_NOT_FOUND',
                message='Please create a restaurant profile first.',
                status=status.HTTP_404_NOT_FOUND,
            )

        missing = []

        # Check profile
        for field in ['name', 'description', 'address']:
            for lang in ['en', 'tr', 'ar']:
                val = getattr(profile, f"{field}_{lang}", None)
                if not val:
                    missing.append(f"profile.{field}.{lang}")

        # Check categories
        categories = MenuCategory.objects.filter(restaurant=profile)
        for cat in categories:
            for lang in ['en', 'tr', 'ar']:
                val = getattr(cat, f"name_{lang}", None)
                if not val:
                    missing.append(f"category.{cat.id}.name.{lang}")

        # Check menu items
        items = MenuItem.objects.filter(restaurant=profile)
        for item in items:
            for field in ['name', 'description']:
                for lang in ['en', 'tr', 'ar']:
                    val = getattr(item, f"{field}_{lang}", None)
                    if not val:
                        missing.append(f"item.{item.id}.{field}.{lang}")

        total_fields = 3 * 3 + len(categories) * 3 + len(items) * 2 * 3
        missing_count = len(missing)
        completed_count = total_fields - missing_count
        percentage = (completed_count / total_fields * 100) if total_fields > 0 else 100.0

        return success_response({
            'completeness_percentage': round(percentage, 2),
            'total_fields_tracked': total_fields,
            'missing_fields': missing,
        })
