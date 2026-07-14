from django.urls import path
from . import views

app_name = 'orders'

urlpatterns = [
    # Cart URLs
    path('cart/', views.CartView.as_view(), name='cart'),
    path('cart/items/', views.CartItemListCreateView.as_view(), name='cart-item-list-create'),
    path('cart/items/<str:pk>/', views.CartItemDetailView.as_view(), name='cart-item-detail'),

    # Order URLs
    path('orders/', views.OrderListCreateView.as_view(), name='order-list-create'),
    path('orders/<int:pk>/', views.OrderDetailView.as_view(), name='order-detail'),
    path('orders/<int:pk>/cancel/', views.OrderCancelView.as_view(), name='order-cancel'),

    # Restaurant Dashboard URLs
    path('restaurant/orders/', views.RestaurantOrderListView.as_view(), name='restaurant-order-list'),
    path('restaurant/orders/<int:pk>/status/', views.RestaurantOrderStatusView.as_view(), name='restaurant-order-status'),

    # Driver Dashboard URLs
    path('driver/orders/available/', views.DriverOrderAvailableListView.as_view(), name='driver-order-available-list'),
    path('driver/orders/<int:pk>/accept/', views.DriverOrderAcceptView.as_view(), name='driver-order-accept'),
    path('driver/orders/<int:pk>/status/', views.DriverOrderStatusView.as_view(), name='driver-order-status'),
]
