from django.urls import path
from . import views

app_name = 'reviews'

urlpatterns = [
    # Submit review for order
    path('orders/<int:id>/review/', views.CreateReviewView.as_view(), name='order-review'),
    
    # Public restaurant reviews
    path('restaurants/<int:id>/reviews/', views.RestaurantReviewsListView.as_view(), name='restaurant-reviews-list'),
]
