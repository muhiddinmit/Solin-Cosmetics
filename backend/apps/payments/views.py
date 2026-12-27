"""
Payment Gateway Availability, Session Initiation, Server-Side Confirmation,
Order Payment History, and Cryptographically Verified Webhook Views.
"""
from __future__ import annotations

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsActiveAuthenticated
from apps.orders.models import Order
from apps.orders.serializers import OrderDetailSerializer
from .models import Payment
from .providers.factory import get_gateways_public_availability
from .serializers import (
    PaymentConfirmInputSerializer,
    PaymentInitiateInputSerializer,
    PaymentPublicSerializer,
)
from .services import (
    confirm_order_payment,
    initiate_order_payment,
    process_webhook,
)


def _resolve_return_base_url(request, explicit_url: str = "") -> str:
    cleaned = (explicit_url or "").strip().rstrip("/")
    if cleaned:
        return cleaned
    origin = (request.META.get("HTTP_ORIGIN") or "").strip().rstrip("/")
    if origin:
        return origin
    return settings.FRONTEND_URL.rstrip("/")


class PaymentGatewaysAvailabilityView(APIView):
    """Returns public gateway availability flags without exposing credentials."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "base_currency": settings.DEFAULT_CURRENCY,
                "secondary_currency": settings.SECONDARY_DISPLAY_CURRENCY,
                "gateways": get_gateways_public_availability(),
            }
        )


class PaymentInitiateView(APIView):
    """Initiates a real payment session with Stripe, PayPal, or Toss Payments."""

    permission_classes = [IsActiveAuthenticated]
    throttle_scope = "checkout"

    def post(self, request):
        serializer = PaymentInitiateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        return_base_url = _resolve_return_base_url(request, data.get("return_base_url", ""))
        payment, client_config = initiate_order_payment(
            request.user,
            order_number=data["order_number"],
            payment_method=data["payment_method"],
            return_base_url=return_base_url,
        )
        return Response(
            {
                "success": True,
                "payment": PaymentPublicSerializer(payment).data,
                "client_config": client_config,
            },
            status=status.HTTP_201_CREATED,
        )


class PaymentConfirmView(APIView):
    """
    Verifies upstream gateway payment authorization server-side and settles
    Order + Inventory atomically.
    """

    permission_classes = [IsActiveAuthenticated]
    throttle_scope = "checkout"

    def post(self, request):
        serializer = PaymentConfirmInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        payment = confirm_order_payment(
            request.user,
            order_number=data["order_number"],
            provider_code=data.get("provider", ""),
            payment_id=str(data["payment_id"]) if data.get("payment_id") else "",
            confirmation_data=data.get("confirmation_data") or {},
        )
        hydrated_order = Order.objects.prefetch_related(
            "items__product", "status_history"
        ).get(pk=payment.order_id)

        succeeded = payment.status == Payment.Status.SUCCEEDED
        return Response(
            {
                "success": succeeded,
                "message": (
                    f"Payment for order {hydrated_order.order_number} verified and confirmed."
                    if succeeded
                    else (payment.failure_message or "Payment authorization was not completed.")
                ),
                "payment": PaymentPublicSerializer(payment).data,
                "order": OrderDetailSerializer(hydrated_order).data,
            },
            status=status.HTTP_200_OK if succeeded else status.HTTP_400_BAD_REQUEST,
        )


class OrderPaymentHistoryView(APIView):
    """Returns payment attempts and transaction history for an order owner."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request, order_number: str):
        order = get_object_or_404(
            Order.objects.prefetch_related("payments__transactions"),
            order_number=order_number,
            user=request.user,
        )
        return Response(
            {
                "order_number": order.order_number,
                "order_status": order.status,
                "payment_status": order.payment_status,
                "grand_total": str(order.grand_total),
                "currency": order.currency,
                "exchange_rate_uzs_snapshot": str(order.exchange_rate_uzs_snapshot),
                "payments": PaymentPublicSerializer(order.payments.all(), many=True).data,
            }
        )


class PaymentWebhookView(APIView):
    """
    CSRF-exempt webhook endpoint for `stripe`, `paypal`, and `toss`.
    Authenticates exclusively via provider cryptographic webhook signatures
    and enforces duplicate replay protection via `PaymentWebhookEvent`.
    """

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, provider: str):
        headers = dict(request.headers)
        for key, value in request.META.items():
            if key.startswith("HTTP_") and isinstance(value, str):
                headers.setdefault(key, value)

        result = process_webhook(
            provider,
            raw_body=request.body,
            headers=headers,
        )
        return Response(result, status=status.HTTP_200_OK)
