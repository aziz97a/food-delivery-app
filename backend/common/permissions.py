"""Custom DRF permission classes for role-based access control.

Every view MUST explicitly declare its permission_classes.
Never bypass these permissions.
"""
from rest_framework.permissions import BasePermission


class IsCustomer(BasePermission):
    """Allows access only to users with the 'customer' role."""
    message = 'Only customers can access this resource.'

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role == 'customer'
        )


class IsRestaurant(BasePermission):
    """Allows access only to users with the 'restaurant' role."""
    message = 'Only restaurant owners can access this resource.'

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role == 'restaurant'
        )


class IsDriver(BasePermission):
    """Allows access only to users with the 'driver' role."""
    message = 'Only delivery drivers can access this resource.'

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role == 'driver'
        )


class IsRestaurantOwner(BasePermission):
    """Checks the user owns the specific restaurant being accessed.
    
    This is an object-level permission that verifies the requesting
    user is the owner of the restaurant in question.
    """
    message = 'You do not own this restaurant.'

    def has_object_permission(self, request, view, obj):
        # obj can be a RestaurantProfile or any model with a restaurant FK
        if hasattr(obj, 'user'):
            return obj.user == request.user
        if hasattr(obj, 'restaurant'):
            return obj.restaurant.user == request.user
        return False


class IsAdmin(BasePermission):
    """Allows access only to staff/admin users."""
    message = 'Admin access required.'

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.is_staff
        )
