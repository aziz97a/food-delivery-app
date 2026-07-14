from django.urls import path
from . import views

app_name = 'restaurants'

urlpatterns = [
    # Customer/Public endpoints
    path('', views.RestaurantListView.as_view(), name='restaurant-list'),
    path('<int:pk>/', views.RestaurantDetailView.as_view(), name='restaurant-detail'),
    path('<int:pk>/menu/', views.RestaurantMenuView.as_view(), name='restaurant-menu'),

    # Restaurant owner endpoints
    path('me/', views.RestaurantMeView.as_view(), name='restaurant-me'),
    path('me/categories/', views.MenuCategoryListCreateView.as_view(), name='category-list-create'),
    path('me/categories/<int:pk>/', views.MenuCategoryDetailView.as_view(), name='category-detail'),
    path('me/items/', views.MenuItemListCreateView.as_view(), name='item-list-create'),
    path('me/items/<int:pk>/', views.MenuItemDetailView.as_view(), name='item-detail'),
    path('me/items/<int:pk>/translations/', views.MenuItemTranslationsView.as_view(), name='item-translations'),
    path('me/translations/status/', views.RestaurantTranslationStatusView.as_view(), name='translation-status'),
]
