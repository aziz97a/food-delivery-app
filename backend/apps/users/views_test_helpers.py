"""Test-only views for verifying role-based permissions.

These views are only registered in the URL config and serve
no production purpose — they exist solely to verify that
permission classes work correctly in integration tests.
"""
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.permissions import IsRestaurant
from common.utils import success_response


class TestRestaurantOnlyView(APIView):
    """Test endpoint that requires restaurant role."""
    permission_classes = [IsAuthenticated, IsRestaurant]

    def get(self, request):
        return success_response({'message': 'Restaurant access granted.'})
