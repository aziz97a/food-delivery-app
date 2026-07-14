from django.urls import path
from . import views

app_name = 'drivers'

urlpatterns = [
    path('profile/me/', views.DriverProfileMeView.as_view(), name='driver-profile-me'),
    path('profile/me/toggle-availability/', views.DriverToggleAvailabilityView.as_view(), name='driver-toggle-availability'),
]
