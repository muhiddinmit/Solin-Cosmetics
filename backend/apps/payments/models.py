"""Payment settlement, transaction history, and idempotent webhook tracking models."""
from __future__ import annotations

from decimal import Decimal
from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedUUIDModel


class Payment(TimeStampedUUIDModel):
    """
    Gateway payment record linked to an Order.
    NEVER stores raw card numbers, PANs, or CVV codes.
    """

    class Provider(models.TextChoices):
        STRIPE = "STRIPE", "Stripe (Card & Google Pay)"
        PAYPAL = "PAYPAL", "PayPal"
        TOSS = "TOSS", "Toss Payments"

    class MethodType(models.TextChoices):
        CARD = "CARD", "Credit / Debit Card"
        GOOGLE_PAY = "GOOGLE_PAY", "Google Pay"
        PAYPAL_WALLET = "PAYPAL_WALLET", "PayPal"
        TOSS_PAY = "TOSS_PAY", "Toss Pay"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        INITIATED = "INITIATED", "Initiated"
        REQUIRES_CONFIRMATION = "REQUIRES_CONFIRMATION", "Requires Confirmation"
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        FAILED = "FAILED", "Failed"
        CANCELLED = "CANCELLED", "Cancelled"
        PARTIALLY_REFUNDED = "PARTIALLY_REFUNDED", "Partially Refunded"
        REFUNDED = "REFUNDED", "Refunded"

    order = models.ForeignKey(
        "orders.Order",
        on_delete=models.PROTECT,
        related_name="payments",
    )
    provider = models.CharField(
        max_length=20,
        choices=Provider.choices,
        db_index=True,
    )
    payment_method_type = models.CharField(
        max_length=24,
        choices=MethodType.choices,
        default=MethodType.CARD,
    )
    provider_order_id = models.CharField(max_length=140, unique=True, db_index=True)
    provider_payment_key = models.CharField(max_length=180, blank=True, db_index=True)
    method_detail = models.CharField(max_length=120, blank=True)

    status = models.CharField(
        max_length=24,
        choices=Status.choices,
        default=Status.INITIATED,
        db_index=True,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="KRW")
    settlement_currency = models.CharField(max_length=3, default="KRW")
    settlement_amount = models.DecimalField(max_digits=12, decimal_places=2)
    refunded_amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    receipt_url = models.URLField(max_length=500, blank=True)
    failure_code = models.CharField(max_length=80, blank=True)
    failure_message = models.CharField(max_length=350, blank=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments_payment"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount__gt=0) & Q(refunded_amount__gte=0),
                name="chk_payment_positive_amount",
            ),
        ]


class PaymentTransaction(TimeStampedUUIDModel):
    """Immutable append-only audit log of gateway lifecycle events."""

    class TransactionType(models.TextChoices):
        INITIATE = "INITIATE", "Initiated"
        CONFIRM = "CONFIRM", "Confirmed"
        WEBHOOK_SYNC = "WEBHOOK_SYNC", "Webhook Sync"
        REFUND = "REFUND", "Refund"
        FAILURE = "FAILURE", "Failure"

    payment = models.ForeignKey(
        Payment,
        on_delete=models.CASCADE,
        related_name="transactions",
    )
    transaction_type = models.CharField(max_length=20, choices=TransactionType.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, default="KRW")
    status = models.CharField(max_length=40)
    provider_reference = models.CharField(max_length=180, blank=True)
    sanitized_payload = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "payments_transaction"
        ordering = ["created_at"]


class PaymentWebhookEvent(TimeStampedUUIDModel):
    """Idempotency registry preventing duplicate webhook execution."""

    provider = models.CharField(max_length=20, choices=Payment.Provider.choices)
    external_event_id = models.CharField(max_length=180)
    event_type = models.CharField(max_length=100)
    payload_hash = models.CharField(max_length=64, blank=True)
    processing_status = models.CharField(max_length=30, default="PROCESSED")
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "payments_webhook_event"
        constraints = [
            models.UniqueConstraint(
                fields=["provider", "external_event_id"],
                name="uniq_provider_webhook_event",
            ),
        ]
