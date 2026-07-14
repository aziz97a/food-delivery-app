from django.urls import path
from . import views

app_name = 'promotions'

urlpatterns = [
    # Coupon validation
    path('promotions/coupons/validate/', views.CouponValidateView.as_view(), name='coupon-validate'),

    # Admin coupons
    path('admin/coupons/', views.AdminCouponCreateView.as_view(), name='admin-coupon-create'),
    path('admin/promotions/stats/', views.AdminPromotionsStatsView.as_view(), name='admin-promotions-stats'),

    # Restaurant coupons
    path('restaurant/coupons/', views.RestaurantCouponListCreateView.as_view(), name='restaurant-coupon-list-create'),
    path('restaurant/coupons/<int:pk>/', views.RestaurantCouponDetailView.as_view(), name='restaurant-coupon-detail'),
    path('restaurant/offers/', views.RestaurantOfferCreateView.as_view(), name='restaurant-offer-create'),

    # Public restaurant offers
    path('restaurants/<int:id>/offers/', views.RestaurantOffersPublicListView.as_view(), name='restaurant-offers-public-list'),
]
