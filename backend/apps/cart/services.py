"""Cart persistence and guest-to-customer merge services."""
from __future__ import annotations

import uuid
from django.db import transaction

from .models import Cart, CartItem


def parse_guest_token(raw_token: str | None) -> uuid.UUID | None:
    if not raw_token:
        return None
    try:
        return uuid.UUID(str(raw_token).strip())
    except (ValueError, TypeError, AttributeError):
        return None


@transaction.atomic
def merge_guest_cart_into_user(user, raw_guest_token: str | None) -> Cart:
    """
    Atomically merges a guest cart (if any) into the authenticated user's cart,
    capping quantities safely against available variant inventory.
    """
    user_cart, _ = Cart.objects.get_or_create(user=user)
    guest_uuid = parse_guest_token(raw_guest_token)
    if not guest_uuid:
        return user_cart

    guest_cart = (
        Cart.objects.select_for_update()
        .filter(guest_token=guest_uuid, user__isnull=True)
        .first()
    )
    if not guest_cart or guest_cart.pk == user_cart.pk:
        return user_cart

    for guest_item in guest_cart.items.select_related("variant", "variant__inventory"):
        variant = guest_item.variant
        if not variant.is_active or not variant.product.is_active:
            continue

        inventory = getattr(variant, "inventory", None)
        max_avail = 99
        if inventory and not inventory.allow_backorder:
            max_avail = min(99, inventory.available_quantity)
        if max_avail <= 0:
            continue

        existing = CartItem.objects.filter(cart=user_cart, variant=variant).first()
        if existing:
            existing.quantity = min(max_avail, existing.quantity + guest_item.quantity)
            existing.save(update_fields=["quantity", "updated_at"])
        else:
            CartItem.objects.create(
                cart=user_cart,
                variant=variant,
                quantity=min(max_avail, guest_item.quantity),
            )

    if not user_cart.applied_coupon_id and guest_cart.applied_coupon_id:
        user_cart.applied_coupon_id = guest_cart.applied_coupon_id
        user_cart.save(update_fields=["applied_coupon", "updated_at"])

    guest_cart.delete()
    return user_cart
