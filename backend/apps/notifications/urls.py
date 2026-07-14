from django.urls import path
from . import views

app_name = 'notifications'

urlpatterns = [
    # Notification list (paginated)
    path('', views.NotificationListView.as_view(), name='notification-list'),

    # Unread count
    path('unread-count/', views.UnreadCountView.as_view(), name='notification-unread-count'),

    # Mark all as read
    path('read-all/', views.MarkAllReadView.as_view(), name='notification-read-all'),

    # Device token registration/listing
    path('device-token/', views.DeviceTokenView.as_view(), name='device-token'),

    # Device token deletion
    path('device-token/<int:pk>/', views.DeviceTokenDeleteView.as_view(), name='device-token-delete'),

    # Single notification detail
    path('<int:pk>/', views.NotificationDetailView.as_view(), name='notification-detail'),

    # Mark single notification as read
    path('<int:pk>/read/', views.MarkAsReadView.as_view(), name='notification-read'),
]
