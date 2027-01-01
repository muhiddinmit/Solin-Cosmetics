"""Serializers for Checkout input validation and Customer Order history/tracking."""
from __future__ import annotations

from rest_framework import serializers

from .models import Order, OrderItem, OrderStatusHistory


class ShippingAddressInputSerializer(serializers.Serializer):
    label = serializers.CharField(max_length=50, required=False, allow_blank=True, default="Home")
    country_code = serializers.CharField(max_length=2, required=False, default="KR")
    state_province = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    city = serializers.CharField(max_length=100)
    postal_code = serializers.CharField(max_length=20)
    street_address_1 = serializers.CharField(max_length=255)
    street_address_2 = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    delivery_notes = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class CheckoutCreateOrderSerializer(serializers.Serializer):
    recipient_name = serializers.CharField(max_length=120)
    recipient_email = serializers.EmailField()
    recipient_phone = serializers.CharField(max_length=30)
    shipping_address = ShippingAddressInputSerializer()
    shipping_method = serializers.ChoiceField(
        choices=Order.ShippingMethod.choices,
        default=Order.ShippingMethod.STANDARD,
    )
    coupon_code = serializers.CharField(max_length=40, required=False, allow_blank=True, default="")
    payment_method = serializers.ChoiceField(
        choices=[
            ("CARD", "Credit / Debit Card"),
            ("GOOGLE_PAY", "Google Pay"),
            ("PAYPAL", "PayPal"),
            ("TOSS", "Toss Payments"),
        ],
        default="CARD",
    )
    customer_note = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
    save_address = serializers.BooleanField(required=False, default=False)


class OrderItemDetailSerializer(serializers.ModelSerializer):
    product_slug = serializers.CharField(source="product.slug", read_only=True)

    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product",
            "product_slug",
            "variant",
            "product_name_snapshot",
            "brand_name_snapshot",
            "variant_name_snapshot",
            "sku_snapshot",
            "thumbnail_url_snapshot",
            "unit_price",
            "discount_unit_price",
            "effective_unit_price",
            "quantity",
            "line_total",
        ]


class OrderStatusHistorySerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderStatusHistory
        fields = ["id", "from_status", "to_status", "note", "created_at"]


class OrderSummarySerializer(serializers.ModelSerializer):
    item_count = serializers.SerializerMethodField()
    first_item_thumbnail = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "status",
            "payment_status",
            "currency",
            "exchange_rate_uzs_snapshot",
            "subtotal_amount",
            "discount_amount",
            "shipping_fee",
            "grand_total",
            "shipping_method",
            "tracking_carrier",
            "tracking_number",
            "item_count",
            "first_item_thumbnail",
            "created_at",
        ]

    def get_item_count(self, obj: Order) -> int:
        return sum(i.quantity for i in obj.items.all())

    def get_first_item_thumbnail(self, obj: Order) -> str:
        items = list(obj.items.all())
        return items[0].thumbnail_url_snapshot if items else ""


class OrderDetailSerializer(serializers.ModelSerializer):
    items = OrderItemDetailSerializer(many=True, read_only=True)
    status_history = OrderStatusHistorySerializer(many=True, read_only=True)
    can_cancel = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "status",
            "payment_status",
            "currency",
            "exchange_rate_uzs_snapshot",
            "subtotal_amount",
            "discount_amount",
            "coupon_code_snapshot",
            "shipping_method",
            "shipping_fee",
            "tax_amount",
            "grand_total",
            "recipient_name",
            "recipient_email",
            "recipient_phone",
            "shipping_address_snapshot",
            "tracking_carrier",
            "tracking_number",
            "customer_note",
            "paid_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "can_cancel",
            "items",
            "status_history",
            "created_at",
        ]

    def get_can_cancel(self, obj: Order) -> bool:
        return obj.status == Order.Status.PENDING_PAYMENT and obj.payment_status in {
            Order.PaymentStatus.UNPAID,
            Order.PaymentStatus.FAILED,
        }
