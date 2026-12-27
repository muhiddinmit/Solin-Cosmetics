"""URL routes for `/api/v1/payments/*`."""
from django.urls import path

from .views import (
    OrderPaymentHistoryView,
    PaymentConfirmView,
    PaymentGatewaysAvailabilityView,
    PaymentInitiateView,
    PaymentWebhookView,
)

app_name = "payments"

urlpatterns = [
    path("gateways/", PaymentGatewaysAvailabilityView.as_view(), name="gateways"),
    path("initiate/", PaymentInitiateView.as_view(), name="initiate"),
    path("confirm/", PaymentConfirmView.as_view(), name="confirm"),
    path("order/<str:order_number>/", OrderPaymentHistoryView.as_view(), name="order-history"),
    path("webhooks/<str:provider>/", PaymentWebhookView.as_view(), name="webhook"),
]
