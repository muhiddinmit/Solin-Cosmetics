"""
Backend-authoritative Checkout & Order Lifecycle Services.
NEVER trusts frontend prices, discounts, shipping fees, or totals.
Uses `transaction.atomic()` + sorted `select_for_update()` inventory locks
to eliminate overselling and race conditions.
"""
from __future__ import annotations

from decimal import Decimal
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import Address
from apps.cart.models import Cart, Coupon, CouponUsage
from apps.cart.services import validate_coupon_for_subtotal
from apps.catalog.models import Inventory
from apps.cms.models import WebsiteSettings
from .models import Order, OrderItem, OrderStatusHistory


def compute_shipping_fee(
    discounted_subtotal: Decimal,
    shipping_method: str,
    site_settings: WebsiteSettings,
) -> Decimal:
    if shipping_method == Order.ShippingMethod.EXPRESS:
        return site_settings.express_shipping_fee
    if discounted_subtotal >= site_settings.free_shipping_threshold:
        return Decimal("0.00")
    return site_settings.standard_shipping_fee


def build_checkout_preview(
    user,
    *,
    shipping_method: str = Order.ShippingMethod.STANDARD,
    coupon_code: str | None = None,
) -> dict:
    """Computes authoritative checkout summary directly from live DB prices & stock."""
    if shipping_method not in Order.ShippingMethod.values:
        raise ValidationError({"shipping_method": "Invalid delivery method."})

    site_settings = WebsiteSettings.get_solo()
    cart = Cart.objects.filter(user=user).select_related("applied_coupon").first()
    if not cart or not cart.items.exists():
        raise ValidationError({"cart": "Your shopping bag is empty."})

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

    lines = []
    subtotal = Decimal("0.00")
    stock_errors = []

    for item in items_qs:
        variant = item.variant
        product = variant.product
        inv = getattr(variant, "inventory", None)

        if not variant.is_active or not product.is_active:
            stock_errors.append(f"'{product.name} ({variant.name})' is no longer available.")
            continue
        if not inv or (not inv.allow_backorder and item.quantity > inv.available_quantity):
            avail = inv.available_quantity if inv else 0
            stock_errors.append(
                f"'{product.name} ({variant.name})' only has {avail} unit(s) available."
            )

        effective_unit = variant.effective_price
        line_total = (effective_unit * item.quantity).quantize(Decimal("0.01"))
        subtotal += line_total
        imgs = list(product.images.all()[:1])
        lines.append(
            {
                "product_id": str(product.id),
                "product_name": product.name,
                "product_slug": product.slug,
                "brand_name": product.brand.name,
                "variant_id": str(variant.id),
                "variant_name": variant.name,
                "sku": variant.sku,
                "thumbnail_url": imgs[0].image_url if imgs else "",
                "unit_price": str(variant.price),
                "effective_unit_price": str(effective_unit),
                "quantity": item.quantity,
                "line_total": str(line_total),
            }
        )

    if stock_errors:
        raise ValidationError({"stock": stock_errors})

    # Resolve coupon: explicit coupon_code overrides/checks, else use cart.applied_coupon
    coupon_obj = None
    discount_amount = Decimal("0.00")
    cleaned_code = (coupon_code or "").strip().upper()
    if cleaned_code:
        coupon_obj = Coupon.objects.filter(code__iexact=cleaned_code).first()
        if not coupon_obj:
            raise ValidationError({"coupon_code": f"Discount code '{cleaned_code}' was not found."})
        discount_amount = validate_coupon_for_subtotal(coupon_obj, subtotal, user=user)
    elif cart.applied_coupon_id:
        coupon_obj = cart.applied_coupon
        discount_amount = validate_coupon_for_subtotal(coupon_obj, subtotal, user=user)

    discounted_subtotal = max(Decimal("0.00"), subtotal - discount_amount)
    standard_fee = compute_shipping_fee(
        discounted_subtotal, Order.ShippingMethod.STANDARD, site_settings
    )
    express_fee = compute_shipping_fee(
        discounted_subtotal, Order.ShippingMethod.EXPRESS, site_settings
    )
    selected_fee = express_fee if shipping_method == Order.ShippingMethod.EXPRESS else standard_fee
    tax_amount = Decimal("0.00")
    grand_total = (discounted_subtotal + selected_fee + tax_amount).quantize(Decimal("0.01"))

    return {
        "currency": site_settings.base_currency,
        "exchange_rate_uzs": str(site_settings.krw_to_uzs_rate),
        "items": lines,
        "item_count": sum(line["quantity"] for line in lines),
        "subtotal_amount": str(subtotal),
        "discount_amount": str(discount_amount),
        "coupon_code": coupon_obj.code if coupon_obj else "",
        "shipping_method": shipping_method,
        "shipping_fee": str(selected_fee),
        "tax_amount": str(tax_amount),
        "grand_total": str(grand_total),
        "shipping_options": [
            {
                "code": Order.ShippingMethod.STANDARD,
                "label": "Standard Delivery (2–4 business days)",
                "fee": str(standard_fee),
                "is_free": standard_fee == Decimal("0.00"),
            },
            {
                "code": Order.ShippingMethod.EXPRESS,
                "label": "Express Priority Delivery (1–2 business days)",
                "fee": str(express_fee),
                "is_free": False,
            },
        ],
    }


@transaction.atomic
def create_order_from_cart(
    user,
    *,
    recipient_name: str,
    recipient_email: str,
    recipient_phone: str,
    shipping_address: dict,
    shipping_method: str = Order.ShippingMethod.STANDARD,
    coupon_code: str | None = None,
    customer_note: str = "",
    save_address: bool = False,
) -> Order:
    """
    Atomically validates stock with row-level locks, recalculates every price &
    coupon on the backend, reserves inventory, creates the Order + OrderItem
    snapshots, records status history, and empties the user's cart.
    """
    if shipping_method not in Order.ShippingMethod.values:
        raise ValidationError({"shipping_method": "Invalid delivery method."})

    site_settings = WebsiteSettings.get_solo()
    cart = (
        Cart.objects.select_for_update()
        .select_related("applied_coupon")
        .filter(user=user)
        .first()
    )
    if not cart:
        raise ValidationError({"cart": "Your shopping bag is empty."})

    cart_items = list(
        cart.items.select_related(
            "variant",
            "variant__product",
            "variant__product__brand",
        )
        .prefetch_related("variant__product__images")
        .order_by("variant_id")
    )
    if not cart_items:
        raise ValidationError({"cart": "Your shopping bag is empty."})

    # Lock inventories in deterministic variant_id order to prevent deadlocks
    variant_ids = [ci.variant_id for ci in cart_items]
    locked_inventories = {
        inv.variant_id: inv
        for inv in Inventory.objects.select_for_update()
        .filter(variant_id__in=variant_ids)
        .order_by("variant_id")
    }

    subtotal = Decimal("0.00")
    order_items_to_create = []

    for ci in cart_items:
        variant = ci.variant
        product = variant.product
        inv = locked_inventories.get(variant.id)

        if not variant.is_active or not product.is_active:
            raise ValidationError(
                {"stock": f"'{product.name} ({variant.name})' is no longer available."}
            )
        if not inv or (not inv.allow_backorder and ci.quantity > inv.available_quantity):
            avail = inv.available_quantity if inv else 0
            raise ValidationError(
                {
                    "stock": f"Insufficient stock for '{product.name} ({variant.name})'. Only {avail} available."
                }
            )

        effective_unit = variant.effective_price
        line_total = (effective_unit * ci.quantity).quantize(Decimal("0.01"))
        subtotal += line_total

        imgs = list(product.images.all()[:1])
        thumb_url = imgs[0].image_url if imgs else ""

        order_items_to_create.append(
            {
                "product": product,
                "variant": variant,
                "inv": inv,
                "product_name_snapshot": product.name,
                "brand_name_snapshot": product.brand.name,
                "variant_name_snapshot": variant.name,
                "sku_snapshot": variant.sku,
                "thumbnail_url_snapshot": thumb_url,
                "unit_price": variant.price,
                "discount_unit_price": variant.discount_price,
                "effective_unit_price": effective_unit,
                "quantity": ci.quantity,
                "line_total": line_total,
            }
        )

    # Lock & validate coupon atomically if present
    coupon_obj = None
    discount_amount = Decimal("0.00")
    cleaned_code = (coupon_code or "").strip().upper()
    if cleaned_code:
        coupon_obj = Coupon.objects.select_for_update().filter(code__iexact=cleaned_code).first()
        if not coupon_obj:
            raise ValidationError({"coupon_code": f"Discount code '{cleaned_code}' was not found."})
        discount_amount = validate_coupon_for_subtotal(coupon_obj, subtotal, user=user)
    elif cart.applied_coupon_id:
        coupon_obj = Coupon.objects.select_for_update().filter(pk=cart.applied_coupon_id).first()
        if coupon_obj:
            discount_amount = validate_coupon_for_subtotal(coupon_obj, subtotal, user=user)

    discounted_subtotal = max(Decimal("0.00"), subtotal - discount_amount)
    shipping_fee = compute_shipping_fee(discounted_subtotal, shipping_method, site_settings)
    tax_amount = Decimal("0.00")
    grand_total = (discounted_subtotal + shipping_fee + tax_amount).quantize(Decimal("0.01"))

    order = Order.objects.create(
        user=user,
        status=Order.Status.PENDING_PAYMENT,
        payment_status=Order.PaymentStatus.UNPAID,
        currency=site_settings.base_currency,
        exchange_rate_uzs_snapshot=site_settings.krw_to_uzs_rate,
        subtotal_amount=subtotal,
        discount_amount=discount_amount,
        coupon=coupon_obj,
        coupon_code_snapshot=coupon_obj.code if coupon_obj else "",
        shipping_method=shipping_method,
        shipping_fee=shipping_fee,
        tax_amount=tax_amount,
        grand_total=grand_total,
        recipient_name=recipient_name.strip(),
        recipient_email=recipient_email.strip().lower(),
        recipient_phone=recipient_phone.strip(),
        shipping_address_snapshot=shipping_address,
        customer_note=(customer_note or "").strip()[:1000],
    )

    for entry in order_items_to_create:
        inv = entry.pop("inv")
        inv.quantity_reserved = F("quantity_reserved") + entry["quantity"]
        inv.save(update_fields=["quantity_reserved", "updated_at"])
        OrderItem.objects.create(order=order, **entry)

    if coupon_obj:
        Coupon.objects.filter(pk=coupon_obj.pk).update(times_used=F("times_used") + 1)
        CouponUsage.objects.create(
            coupon=coupon_obj,
            user=user,
            order_number=order.order_number,
        )

    OrderStatusHistory.objects.create(
        order=order,
        from_status="",
        to_status=Order.Status.PENDING_PAYMENT,
        note="Order created and inventory reserved awaiting payment confirmation.",
        changed_by=user,
    )

    if save_address:
        Address.objects.create(
            user=user,
            label=(shipping_address.get("label") or "Shipping")[:50],
            recipient_name=recipient_name.strip()[:120],
            phone_number=recipient_phone.strip()[:30],
            postal_code=(shipping_address.get("postal_code") or "")[:20],
            country_code=(shipping_address.get("country_code") or "KR")[:2].upper(),
            state_province=(shipping_address.get("state_province") or "")[:100],
            city=(shipping_address.get("city") or "")[:100],
            street_address_1=(shipping_address.get("street_address_1") or "")[:255],
            street_address_2=(shipping_address.get("street_address_2") or "")[:255],
            delivery_notes=(shipping_address.get("delivery_notes") or "")[:300],
            is_default_shipping=not user.addresses.filter(is_default_shipping=True).exists(),
        )

    # Clear cart after successful reservation & order creation
    cart.items.all().delete()
    cart.applied_coupon = None
    cart.save(update_fields=["applied_coupon", "updated_at"])

    return order


@transaction.atomic
def cancel_unpaid_customer_order(user, order_number: str) -> Order:
    """
    Allows a customer to cancel an unpaid `PENDING_PAYMENT` order,
    atomically releasing reserved inventory back to available stock.
    """
    order = (
        Order.objects.select_for_update()
        .filter(order_number=order_number, user=user)
        .first()
    )
    if not order:
        raise ValidationError({"order": "Order not found."})

    if order.status != Order.Status.PENDING_PAYMENT or order.payment_status not in {
        Order.PaymentStatus.UNPAID,
        Order.PaymentStatus.FAILED,
    }:
        raise ValidationError(
            {
                "status": "Only unpaid orders awaiting payment can be cancelled directly. Contact support for paid order refunds."
            }
        )

    items = list(order.items.order_by("variant_id"))
    variant_ids = [it.variant_id for it in items]
    locked_invs = {
        inv.variant_id: inv
        for inv in Inventory.objects.select_for_update()
        .filter(variant_id__in=variant_ids)
        .order_by("variant_id")
    }
    for it in items:
        inv = locked_invs.get(it.variant_id)
        if inv:
            inv.quantity_reserved = max(0, inv.quantity_reserved - it.quantity)
            inv.save(update_fields=["quantity_reserved", "updated_at"])

    prev = order.status
    order.status = Order.Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.save(update_fields=["status", "cancelled_at", "updated_at"])

    OrderStatusHistory.objects.create(
        order=order,
        from_status=prev,
        to_status=Order.Status.CANCELLED,
        note="Cancelled by customer before payment; reserved inventory released.",
        changed_by=user,
    )
    return order
