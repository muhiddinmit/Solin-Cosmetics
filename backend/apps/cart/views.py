"""Shopping cart & coupon REST views supporting both guest and authenticated shoppers."""
from __future__ import annotations

from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import CartItem, Coupon
from .services import (
    GUEST_CART_COOKIE,
    add_item_to_cart,
    calculate_cart_summary,
    resolve_or_create_cart,
    validate_coupon_for_subtotal,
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
    """Returns active cart line items and authoritative backend totals, or clears the cart."""

    permission_classes = [AllowAny]

    def get(self, request):
        cart, guest_token = resolve_or_create_cart(request, create=False)
        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        resp = Response({"cart": summary})
        return _attach_guest_cookie(resp, guest_token)

    @transaction.atomic
    def delete(self, request):
        cart, guest_token = resolve_or_create_cart(request, create=False)
        if cart:
            cart.items.all().delete()
            cart.applied_coupon = None
            cart.save(update_fields=["applied_coupon", "updated_at"])
        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        return _attach_guest_cookie(
            Response({"success": True, "message": "Shopping bag cleared.", "cart": summary}),
            guest_token,
        )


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


class CartCouponApplyView(APIView):
    """Validates a promotional discount code on the backend and attaches it to the active cart."""

    permission_classes = [AllowAny]

    @transaction.atomic
    def post(self, request):
        code = (request.data.get("code") or request.data.get("coupon_code") or "").strip().upper()
        if not code:
            raise ValidationError({"coupon_code": "Please enter a discount code."})

        cart, guest_token = resolve_or_create_cart(request, create=False)
        if not cart or not cart.items.exists():
            raise ValidationError(
                {"coupon_code": "Add items to your shopping bag before applying a code."}
            )

        coupon = Coupon.objects.filter(code__iexact=code).first()
        if not coupon:
            raise ValidationError({"coupon_code": f"Discount code '{code}' was not found."})

        subtotal = Decimal("0.00")
        for item in cart.items.select_related("variant"):
            subtotal += (item.variant.effective_price * item.quantity).quantize(Decimal("0.01"))

        validate_coupon_for_subtotal(coupon, subtotal, user=request.user)
        cart.applied_coupon = coupon
        cart.save(update_fields=["applied_coupon", "updated_at"])

        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        return _attach_guest_cookie(
            Response(
                {
                    "success": True,
                    "message": f"Discount code '{coupon.code}' applied.",
                    "cart": summary,
                }
            ),
            guest_token,
        )


class CartCouponRemoveView(APIView):
    """Removes any applied coupon from the active cart."""

    permission_classes = [AllowAny]

    def delete(self, request):
        cart, guest_token = resolve_or_create_cart(request, create=False)
        if cart and cart.applied_coupon_id:
            cart.applied_coupon = None
            cart.save(update_fields=["applied_coupon", "updated_at"])
        summary = calculate_cart_summary(cart, user=request.user)
        if guest_token:
            summary["guest_token"] = guest_token
        return _attach_guest_cookie(
            Response({"success": True, "message": "Discount code removed.", "cart": summary}),
            guest_token,
        )
