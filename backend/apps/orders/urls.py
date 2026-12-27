from django.urls import path

from .views import (
    CheckoutCreateOrderView,
    CheckoutPreviewView,
    CustomerOrderCancelView,
    CustomerOrderDetailView,
    CustomerOrderListView,
)

app_name = "orders"

checkout_urlpatterns = [
    path("preview/", CheckoutPreviewView.as_view(), name="checkout-preview"),
    path("orders/", CheckoutCreateOrderView.as_view(), name="checkout-create-order"),
]

urlpatterns = [
    path("", CustomerOrderListView.as_view(), name="order-list"),
    path("<str:order_number>/", CustomerOrderDetailView.as_view(), name="order-detail"),
    path("<str:order_number>/cancel/", CustomerOrderCancelView.as_view(), name="order-cancel"),
]
