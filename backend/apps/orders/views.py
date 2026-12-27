"""Checkout preview/creation and authenticated Customer Order History & Tracking views."""
from __future__ import annotations

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.serializers import AddressSerializer
from apps.common.pagination import StandardResultsSetPagination
from apps.common.permissions import IsActiveAuthenticated
from .models import Order
from .serializers import (
    CheckoutCreateOrderSerializer,
    OrderDetailSerializer,
    OrderSummarySerializer,
)
from .services import (
    build_checkout_preview,
    cancel_unpaid_customer_order,
    create_order_from_cart,
)


class CheckoutPreviewView(APIView):
    """Returns authoritative backend order summary + customer's saved addresses."""

    permission_classes = [IsActiveAuthenticated]

    def post(self, request):
        shipping_method = request.data.get("shipping_method") or Order.ShippingMethod.STANDARD
        coupon_code = request.data.get("coupon_code")
        summary = build_checkout_preview(
            request.user,
            shipping_method=shipping_method,
            coupon_code=coupon_code,
        )
        addresses = AddressSerializer(request.user.addresses.all(), many=True).data
        return Response(
            {
                "summary": summary,
                "saved_addresses": addresses,
                "customer": {
                    "full_name": request.user.full_name,
                    "email": request.user.email,
                    "phone_number": request.user.phone_number,
                },
            }
        )


class CheckoutCreateOrderView(APIView):
    """Creates an authoritative Order from the user's cart with atomic stock reservation."""

    permission_classes = [IsActiveAuthenticated]
    throttle_scope = "checkout"

    def post(self, request):
        serializer = CheckoutCreateOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        order = create_order_from_cart(
            request.user,
            recipient_name=data["recipient_name"],
            recipient_email=data["recipient_email"],
            recipient_phone=data["recipient_phone"],
            shipping_address=data["shipping_address"],
            shipping_method=data["shipping_method"],
            coupon_code=data.get("coupon_code"),
            customer_note=data.get("customer_note", ""),
            save_address=data.get("save_address", False),
        )
        hydrated = (
            Order.objects.prefetch_related("items__product", "status_history")
            .get(pk=order.pk)
        )
        return Response(
            {
                "success": True,
                "message": f"Order {order.order_number} confirmed and inventory reserved.",
                "selected_payment_method": data["payment_method"],
                "order": OrderDetailSerializer(hydrated).data,
            },
            status=status.HTTP_201_CREATED,
        )


class CustomerOrderListView(ListAPIView):
    """Paginated order history strictly scoped to the authenticated customer."""

    permission_classes = [IsActiveAuthenticated]
    serializer_class = OrderSummarySerializer
    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        return (
            Order.objects.filter(user=self.request.user)
            .prefetch_related("items")
            .order_by("-created_at")
        )


class CustomerOrderDetailView(APIView):
    """Detailed order view and tracking timeline strictly scoped to the order owner."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request, order_number: str):
        order = get_object_or_404(
            Order.objects.prefetch_related("items__product", "status_history"),
            order_number=order_number,
            user=request.user,
        )
        return Response({"order": OrderDetailSerializer(order).data})


class CustomerOrderCancelView(APIView):
    """Cancels an unpaid order and releases reserved inventory atomically."""

    permission_classes = [IsActiveAuthenticated]

    def post(self, request, order_number: str):
        order = cancel_unpaid_customer_order(request.user, order_number)
        hydrated = Order.objects.prefetch_related("items__product", "status_history").get(
            pk=order.pk
        )
        return Response(
            {
                "success": True,
                "message": f"Order {order.order_number} has been cancelled and reserved inventory released.",
                "order": OrderDetailSerializer(hydrated).data,
            }
        )
