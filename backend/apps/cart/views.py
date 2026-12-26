"""Shopping cart REST views supporting both guest and authenticated shoppers."""
from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CartItem
from .services import (
    GUEST_CART_COOKIE,
    add_item_to_cart,
    calculate_cart_summary,
    resolve_or_create_cart,
)


def _attach_guest_cookie(response: Response, guest_token: str | None) -> Response:
    if guest_token:
        response.set_cookie(
            GUEST_CART_COOKIE,
            guest_token,
            max_age=60 * 60 * 24 * 30,
            httponly=False,
            samesite="Lax",
        )
    return response


class CartDetailView(APIView):
    """Returns active cart line items and authoritative backend totals."""

    permission_classes = [AllowAny]

    def get(self, request):
        cart, guest_token = resolve_or_create_cart(request, create=False)
        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        resp = Response({"cart": summary})
        return _attach_guest_cookie(resp, guest_token)


class CartItemAddView(APIView):
    """Adds a product/variant to the guest or authenticated customer cart."""

    permission_classes = [AllowAny]

    def post(self, request):
        cart, guest_token = resolve_or_create_cart(request, create=True)
        quantity = int(request.data.get("quantity", 1))
        add_item_to_cart(
            cart,
            variant_id=request.data.get("variant_id"),
            product_id=request.data.get("product_id"),
            quantity=quantity,
        )
        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        resp = Response(
            {
                "success": True,
                "message": "Added to your shopping bag.",
                "cart": summary,
            },
            status=status.HTTP_201_CREATED,
        )
        return _attach_guest_cookie(resp, guest_token)


class CartItemDetailView(APIView):
    """Updates quantity or removes an item from the active cart."""

    permission_classes = [AllowAny]

    @transaction.atomic
    def patch(self, request, item_id):
        cart, guest_token = resolve_or_create_cart(request, create=False)
        if not cart:
            raise ValidationError("Active shopping cart not found.")
        item = get_object_or_404(
            CartItem.objects.select_related("variant", "variant__inventory"),
            pk=item_id,
            cart=cart,
        )
        quantity = int(request.data.get("quantity", 1))
        if quantity <= 0:
            item.delete()
        else:
            inv = getattr(item.variant, "inventory", None)
            if inv and not inv.allow_backorder and quantity > inv.available_quantity:
                raise ValidationError(
                    {"quantity": f"Only {inv.available_quantity} unit(s) available."}
                )
            item.quantity = min(99, quantity)
            item.save(update_fields=["quantity", "updated_at"])

        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        return _attach_guest_cookie(Response({"success": True, "cart": summary}), guest_token)

    def delete(self, request, item_id):
        cart, guest_token = resolve_or_create_cart(request, create=False)
        if cart:
            CartItem.objects.filter(pk=item_id, cart=cart).delete()
        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        return _attach_guest_cookie(Response({"success": True, "cart": summary}), guest_token)
