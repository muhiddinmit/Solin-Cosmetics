"""Normalized order, order line item snapshot, and tracking timeline models."""
from __future__ import annotations

import secrets
from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


def generate_order_number() -> str:
    date_part = timezone.now().strftime("%Y%m%d")
    token_part = secrets.token_hex(3).upper()
    return f"SLN-{date_part}-{token_part}"


class Order(TimeStampedUUIDModel):
    """Authoritative e-commerce order calculated exclusively on the backend."""

    class Status(models.TextChoices):
        PENDING_PAYMENT = "PENDING_PAYMENT", "Pending Payment"
        CONFIRMED = "CONFIRMED", "Confirmed"
        PROCESSING = "PROCESSING", "Processing"
        SHIPPED = "SHIPPED", "Shipped"
        DELIVERED = "DELIVERED", "Delivered"
        CANCELLED = "CANCELLED", "Cancelled"
        REFUNDED = "REFUNDED", "Refunded"

    class PaymentStatus(models.TextChoices):
        UNPAID = "UNPAID", "Unpaid"
        PAID = "PAID", "Paid"
        FAILED = "FAILED", "Failed"
        PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED", "Partially Refunded"
        REFUNDED = "REFUNDED", "Refunded"

    class ShippingMethod(models.TextChoices):
        STANDARD = "STANDARD", "Standard Delivery"
        EXPRESS = "EXPRESS", "Express Delivery"

    order_number = models.CharField(
        max_length=32,
        unique=True,
        db_index=True,
        default=generate_order_number,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="orders",
    )
    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.PENDING_PAYMENT,
        db_index=True,
    )
    payment_status = models.CharField(
        max_length=24,
        choices=PaymentStatus.choices,
        default=PaymentStatus.UNPAID,
        db_index=True,
    )

    currency = models.CharField(max_length=3, default="KRW")
    exchange_rate_uzs_snapshot = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        default=Decimal("9.3000"),
    )

    subtotal_amount = models.DecimalField(max_digits=12, decimal_places=2)
    discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    coupon = models.ForeignKey(
        "cart.Coupon",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="orders",
    )
    coupon_code_snapshot = models.CharField(max_length=40, blank=True)

    shipping_method = models.CharField(
        max_length=20,
        choices=ShippingMethod.choices,
        default=ShippingMethod.STANDARD,
    )
    shipping_fee = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    tax_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)

    recipient_name = models.CharField(max_length=120)
    recipient_email = models.EmailField()
    recipient_phone = models.CharField(max_length=30)
    shipping_address_snapshot = models.JSONField(default=dict)

    tracking_carrier = models.CharField(max_length=80, blank=True)
    tracking_number = models.CharField(max_length=100, blank=True)
    customer_note = models.TextField(blank=True)

    paid_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "orders_order"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(subtotal_amount__gte=0) & Q(grand_total__gte=0),
                name="chk_order_non_negative_totals",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="idx_order_user_date"),
            models.Index(fields=["status", "-created_at"], name="idx_order_status_date"),
            models.Index(
                fields=["payment_status", "-created_at"],
                name="idx_order_paystatus_date",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.order_number} ({self.status})"


class OrderItem(TimeStampedUUIDModel):
    """Immutable snapshot of a purchased item within an Order."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.PROTECT,
        related_name="order_items",
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant",
        on_delete=models.PROTECT,
        related_name="order_items",
    )

    product_name_snapshot = models.CharField(max_length=220)
    brand_name_snapshot = models.CharField(max_length=120)
    variant_name_snapshot = models.CharField(max_length=120)
    sku_snapshot = models.CharField(max_length=64)
    thumbnail_url_snapshot = models.URLField(max_length=500, blank=True)

    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    discount_unit_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    effective_unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        db_table = "orders_order_item"
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity__gte=1) & Q(line_total__gte=0),
                name="chk_order_item_positive_qty",
            ),
        ]


class OrderStatusHistory(TimeStampedUUIDModel):
    """Audit trail powering customer order tracking timelines."""

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=24, blank=True)
    to_status = models.CharField(max_length=24)
    note = models.CharField(max_length=300, blank=True)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = "orders_status_history"
        ordering = ["created_at"]
