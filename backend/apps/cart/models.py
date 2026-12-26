"""Persistent guest/customer shopping cart and promotional coupon models."""
from __future__ import annotations

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class Coupon(TimeStampedUUIDModel):
    """Promotional discount code validated exclusively on the backend."""

    class DiscountType(models.TextChoices):
        PERCENTAGE = "PERCENTAGE", "Percentage"
        FIXED_AMOUNT = "FIXED_AMOUNT", "Fixed Amount"

    code = models.CharField(max_length=40, unique=True, db_index=True)
    description = models.CharField(max_length=240, blank=True)
    discount_type = models.CharField(
        max_length=20,
        choices=DiscountType.choices,
        default=DiscountType.PERCENTAGE,
    )
    discount_value = models.DecimalField(max_digits=12, decimal_places=2)
    min_order_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    max_discount_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    valid_from = models.DateTimeField(default=timezone.now)
    valid_until = models.DateTimeField()
    usage_limit_total = models.PositiveIntegerField(null=True, blank=True)
    usage_limit_per_user = models.PositiveIntegerField(default=1)
    times_used = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "cart_coupon"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(discount_value__gt=0),
                name="chk_coupon_discount_positive",
            ),
            models.CheckConstraint(
                condition=~Q(discount_type="PERCENTAGE") | Q(discount_value__lte=100),
                name="chk_coupon_percentage_lte_100",
            ),
            models.CheckConstraint(
                condition=Q(valid_until__gt=F("valid_from")),
                name="chk_coupon_valid_window",
            ),
        ]

    def __str__(self) -> str:
        return self.code

    def save(self, *args, **kwargs) -> None:
        if self.code:
            self.code = self.code.strip().upper()
        super().save(*args, **kwargs)


class CouponUsage(TimeStampedUUIDModel):
    """Per-customer redemption tracking for usage limits."""

    coupon = models.ForeignKey(
        Coupon,
        on_delete=models.CASCADE,
        related_name="usages",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="coupon_usages",
    )
    order_number = models.CharField(max_length=40, blank=True)

    class Meta:
        db_table = "cart_coupon_usage"
        indexes = [
            models.Index(fields=["coupon", "user"], name="idx_coupon_usage_user"),
        ]


class Cart(TimeStampedUUIDModel):
    """Persistent shopping cart supporting both guests and authenticated users."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="cart",
    )
    guest_token = models.UUIDField(
        null=True,
        blank=True,
        unique=True,
        db_index=True,
    )
    applied_coupon = models.ForeignKey(
        Coupon,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="active_carts",
    )
    currency = models.CharField(max_length=3, default="KRW")
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cart_cart"
        constraints = [
            models.CheckConstraint(
                condition=Q(user__isnull=False) | Q(guest_token__isnull=False),
                name="chk_cart_has_owner_or_guest_token",
            ),
        ]

    def __str__(self) -> str:
        owner = self.user.email if self.user_id else f"guest:{self.guest_token}"
        return f"Cart<{owner}>"


class CartItem(TimeStampedUUIDModel):
    """Line item inside a shopping cart."""

    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items",
    )
    variant = models.ForeignKey(
        "catalog.ProductVariant",
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "cart_cart_item"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["cart", "variant"],
                name="uniq_cart_variant_item",
            ),
            models.CheckConstraint(
                condition=Q(quantity__gte=1) & Q(quantity__lte=99),
                name="chk_cart_item_quantity_range",
            ),
        ]
