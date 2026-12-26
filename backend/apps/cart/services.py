"""
Cart persistence, backend-authoritative calculation, stock validation,
and guest-to-customer merge services.
"""
from __future__ import annotations

import uuid
from decimal import Decimal
from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.catalog.models import Product, ProductVariant
from apps.cms.models import WebsiteSettings
from .models import Cart, CartItem, Coupon, CouponUsage

GUEST_CART_HEADER = "HTTP_X_GUEST_CART_TOKEN"
GUEST_CART_COOKIE = "solin_guest_cart"


def parse_guest_token(raw_token: str | None) -> uuid.UUID | None:
    if not raw_token:
        return None
    try:
        return uuid.UUID(str(raw_token).strip())
    except (ValueError, TypeError, AttributeError):
        return None


def resolve_or_create_cart(request, *, create: bool = True) -> tuple[Cart | None, str | None]:
    """Resolves the active cart for either an authenticated user or a guest token."""
    if request.user and request.user.is_authenticated:
        if create:
            cart, _ = Cart.objects.get_or_create(user=request.user)
            return cart, None
        return Cart.objects.filter(user=request.user).first(), None

    raw_token = request.META.get(GUEST_CART_HEADER) or request.COOKIES.get(GUEST_CART_COOKIE)
    guest_uuid = parse_guest_token(raw_token)
    if guest_uuid:
        existing = Cart.objects.filter(guest_token=guest_uuid, user__isnull=True).first()
        if existing:
            return existing, str(existing.guest_token)

    if not create:
        return None, str(guest_uuid) if guest_uuid else None

    new_uuid = guest_uuid or uuid.uuid4()
    cart, _ = Cart.objects.get_or_create(
        guest_token=new_uuid,
        defaults={"user": None},
    )
    return cart, str(cart.guest_token)


def validate_coupon_for_subtotal(coupon: Coupon, subtotal: Decimal, user=None) -> Decimal:
    """Validates coupon eligibility and returns exact discount amount."""
    now = timezone.now()
    if not coupon.is_active or coupon.valid_from > now or coupon.valid_until < now:
        raise ValidationError({"coupon_code": "This discount code is inactive or expired."})
    if coupon.usage_limit_total is not None and coupon.times_used >= coupon.usage_limit_total:
        raise ValidationError({"coupon_code": "This discount code has reached its redemption limit."})
    if subtotal < coupon.min_order_amount:
        raise ValidationError(
            {
                "coupon_code": f"Minimum subtotal of ₩{int(coupon.min_order_amount):,} is required for this code."
            }
        )
    if user and user.is_authenticated and coupon.usage_limit_per_user:
        user_uses = CouponUsage.objects.filter(coupon=coupon, user=user).count()
        if user_uses >= coupon.usage_limit_per_user:
            raise ValidationError(
                {"coupon_code": "You have already used this discount code the maximum number of times."}
            )

    if coupon.discount_type == Coupon.DiscountType.PERCENTAGE:
        discount = (subtotal * coupon.discount_value / Decimal("100")).quantize(Decimal("0.01"))
    else:
        discount = coupon.discount_value

    if coupon.max_discount_amount is not None:
        discount = min(discount, coupon.max_discount_amount)
    return min(discount, subtotal)


def calculate_cart_summary(cart: Cart | None, user=None) -> dict:
    """Computes authoritative cart totals from live database product/variant prices."""
    site_settings = WebsiteSettings.get_solo()
    if cart is None:
        return {
            "id": None,
            "currency": site_settings.base_currency,
            "item_count": 0,
            "items": [],
            "subtotal": "0.00",
            "discount_amount": "0.00",
            "applied_coupon_code": "",
            "shipping_fee": "0.00",
            "free_shipping_threshold": str(site_settings.free_shipping_threshold),
            "amount_until_free_shipping": str(site_settings.free_shipping_threshold),
            "grand_total": "0.00",
        }

    items_qs = (
        cart.items.select_related(
            "variant",
            "variant__inventory",
            "variant__product",
            "variant__product__brand",
        )
        .prefetch_related("variant__product__images")
        .order_by("created_at")
    )

    serialized_items = []
    subtotal = Decimal("0.00")
    total_qty = 0

    for item in items_qs:
        variant = item.variant
        product = variant.product
        inv = getattr(variant, "inventory", None)
        avail = inv.available_quantity if inv else 0
        in_stock = bool(variant.is_active and product.is_active and inv and inv.is_in_stock)

        unit_price = variant.price
        effective_unit = variant.effective_price
        line_total = (effective_unit * item.quantity).quantize(Decimal("0.01"))
        subtotal += line_total
        total_qty += item.quantity

        images = list(product.images.all()[:1])
        thumb_url = images[0].image_url if images else ""

        serialized_items.append(
            {
                "id": str(item.id),
                "product_id": str(product.id),
                "product_name": product.name,
                "product_slug": product.slug,
                "brand_name": product.brand.name,
                "variant_id": str(variant.id),
                "variant_name": variant.name,
                "sku": variant.sku,
                "thumbnail_url": thumb_url,
                "unit_price": str(unit_price),
                "effective_unit_price": str(effective_unit),
                "quantity": item.quantity,
                "line_total": str(line_total),
                "in_stock": in_stock,
                "available_quantity": avail,
            }
        )

    discount_amount = Decimal("0.00")
    coupon_code = ""
    if cart.applied_coupon_id and subtotal > 0:
        try:
            discount_amount = validate_coupon_for_subtotal(
                cart.applied_coupon, subtotal, user=user
            )
            coupon_code = cart.applied_coupon.code
        except ValidationError:
            cart.applied_coupon = None
            cart.save(update_fields=["applied_coupon", "updated_at"])

    discounted_subtotal = max(Decimal("0.00"), subtotal - discount_amount)
    if total_qty == 0:
        shipping_fee = Decimal("0.00")
    elif discounted_subtotal >= site_settings.free_shipping_threshold:
        shipping_fee = Decimal("0.00")
    else:
        shipping_fee = site_settings.standard_shipping_fee

    remaining_free = max(
        Decimal("0.00"), site_settings.free_shipping_threshold - discounted_subtotal
    )
    grand_total = discounted_subtotal + shipping_fee

    return {
        "id": str(cart.id),
        "currency": site_settings.base_currency,
        "item_count": total_qty,
        "items": serialized_items,
        "subtotal": str(subtotal),
        "discount_amount": str(discount_amount),
        "applied_coupon_code": coupon_code,
        "shipping_fee": str(shipping_fee),
        "free_shipping_threshold": str(site_settings.free_shipping_threshold),
        "amount_until_free_shipping": str(remaining_free),
        "grand_total": str(grand_total),
    }


@transaction.atomic
def add_item_to_cart(
    cart: Cart,
    *,
    variant_id: str | None = None,
    product_id: str | None = None,
    quantity: int = 1,
) -> CartItem:
    if quantity < 1 or quantity > 99:
        raise ValidationError({"quantity": "Quantity must be between 1 and 99."})

    if variant_id:
        variant = get_object_or_404(
            ProductVariant.objects.select_related("product", "inventory"),
            pk=variant_id,
            is_active=True,
            product__is_active=True,
        )
    elif product_id:
        product = get_object_or_404(Product, pk=product_id, is_active=True)
        variant = (
            product.variants.select_related("inventory")
            .filter(is_active=True)
            .order_by("-is_default", "display_order")
            .first()
        )
        if not variant:
            raise ValidationError({"product_id": "This product has no purchasable variant."})
    else:
        raise ValidationError("Either variant_id or product_id is required.")

    inv = getattr(variant, "inventory", None)
    if not inv or not inv.is_in_stock:
        raise ValidationError({"stock": "This item is currently out of stock."})

    item = CartItem.objects.select_for_update().filter(cart=cart, variant=variant).first()
    desired_qty = (item.quantity + quantity) if item else quantity
    if not inv.allow_backorder and desired_qty > inv.available_quantity:
        raise ValidationError(
            {"quantity": f"Only {inv.available_quantity} unit(s) currently available in stock."}
        )
    if desired_qty > 99:
        raise ValidationError({"quantity": "Maximum 99 units per item allowed."})

    if item:
        item.quantity = desired_qty
        item.save(update_fields=["quantity", "updated_at"])
        return item
    return CartItem.objects.create(cart=cart, variant=variant, quantity=desired_qty)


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

    for guest_item in guest_cart.items.select_related(
        "variant", "variant__product", "variant__inventory"
    ):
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
