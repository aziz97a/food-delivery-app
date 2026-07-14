from django.urls import path
from .views import (
    PaymentInitiateView,
    PaymentStatusView,
    AdminRefundView,
    StripeWebhookView,
    IyzicoWebhookView
)

app_name = 'payments'

urlpatterns = [
    path('initiate/', PaymentInitiateView.as_view(), name='initiate'),
    path('<int:order_id>/', PaymentStatusView.as_view(), name='status'),
    path('<int:order_id>/refund/', AdminRefundView.as_view(), name='refund'),
    path('stripe/webhook/', StripeWebhookView.as_view(), name='stripe_webhook'),
    path('iyzico/webhook/', IyzicoWebhookView.as_view(), name='iyzico_webhook'),
]
