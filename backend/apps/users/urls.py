"""URL routing for authentication endpoints.

All routes are prefixed with /api/v1/auth/ (configured in core/urls.py).
"""
from django.conf import settings
from django.urls import path

from . import views

app_name = 'users'

urlpatterns = [
    path('register/', views.RegisterView.as_view(), name='register'),
    path('login/', views.LoginView.as_view(), name='login'),
    path('refresh/', views.CustomTokenRefreshView.as_view(), name='token-refresh'),
    path('logout/', views.LogoutView.as_view(), name='logout'),
    path('me/', views.MeView.as_view(), name='me'),
    path('verify-phone/', views.VerifyPhoneView.as_view(), name='verify-phone'),
    path('resend-otp/', views.ResendOTPView.as_view(), name='resend-otp'),
]

# Test-only endpoints — only available in DEBUG mode or during testing
import sys
if settings.DEBUG or 'test' in sys.argv or 'pytest' in sys.modules:
    from .views_test_helpers import TestRestaurantOnlyView
    urlpatterns += [
        path('test-restaurant-only/', TestRestaurantOnlyView.as_view(), name='test-restaurant-only'),
    ]
