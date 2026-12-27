"""Serializers for Payment initiation, confirmation, transaction history, and Admin refunds."""
from __future__ import annotations

from rest_framework import serializers

from .models import Payment, PaymentTransaction


class PaymentInitiateInputSerializer(serializers.Serializer):
    order_number = serializers.CharField(max_length=32)
    payment_method = serializers.ChoiceField(
        choices=[
            ("CARD", "Credit / Debit Card"),
            ("GOOGLE_PAY", "Google Pay"),
            ("PAYPAL", "PayPal"),
            ("TOSS", "Toss Payments"),
        ]
    )
    return_base_url = serializers.URLField(required=False, allow_blank=True, default="")


class PaymentConfirmInputSerializer(serializers.Serializer):
    order_number = serializers.CharField(max_length=32)
    provider = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    payment_id = serializers.UUIDField(required=False, allow_null=True)
    confirmation_data = serializers.DictField(required=False, default=dict)


class AdminRefundInputSerializer(serializers.Serializer):
    refund_amount = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    restock = serializers.BooleanField(required=False, default=False)


class PaymentTransactionPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentTransaction
        fields = [
            "id",
            "transaction_type",
            "amount",
            "currency",
            "status",
            "provider_reference",
            "created_at",
        ]


class PaymentPublicSerializer(serializers.ModelSerializer):
    transactions = PaymentTransactionPublicSerializer(many=True, read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "provider",
            "payment_method_type",
            "provider_order_id",
            "method_detail",
            "status",
            "amount",
            "currency",
            "settlement_currency",
            "settlement_amount",
            "refunded_amount",
            "receipt_url",
            "failure_code",
            "failure_message",
            "confirmed_at",
            "created_at",
            "transactions",
        ]
