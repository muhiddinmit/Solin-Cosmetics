"""
Phase 6 Automated Verification Suite:
- Cart Coupon application, minimum threshold / expiry validation, & removal
- Checkout Preview & Authoritative Order Creation (zero trust in client totals)
- Atomic inventory reservation (`select_for_update`), oversell rejection, & coupon usage tracking
- Customer Order History, owner-only access isolation, & unpaid order cancellation releasing stock
- Frontend static gateway serving /cart.html, /checkout.html, and /orders.html
"""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.management import call_command
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import Address, User
from apps.cart.models import Coupon, CouponUsage
from apps.catalog.models import Inventory, Product
from apps.orders.models import Order

PWD = "StrongPassword!2026"

SHIPPING_PAYLOAD = {
    "recipient_name": "Dilnoza Karimova",
    "recipient_email": "dilnoza@solin.com",
    "recipient_phone": "+82-10-5555-0192",
    "shipping_method": "EXPRESS",
    "payment_method": "GOOGLE_PAY",
    "save_address": True,
    "shipping_address": {
        "country_code": "KR",
        "city": "Seoul",
        "postal_code": "06021",
        "street_address_1": "42 Dosan-daero, Gangnam-gu",
        "street_address_2": "Suite 401",
    },
}


@pytest.mark.django_db
class TestPhase6CartCheckoutAndOrders:
    def setup_method(self):
        call_command("seed_sample_products")
        self.user = User.objects.create_user(
            email="dilnoza@solin.com",
            password=PWD,
            first_name="Dilnoza",
            last_name="Karimova",
        )
        self.other_user = User.objects.create_user(
            email="other@solin.com",
            password=PWD,
            first_name="Other",
            last_name="Buyer",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.product = Product.objects.get(sku_prefix="SLN-FC-001")  # effective_price = 32,000 KRW
        self.variant = self.product.variants.filter(is_default=True).first()

    def test_cart_coupon_validation_and_removal(self):
        # Add 2 units -> subtotal = 64,000 KRW
        add_res = self.client.post(
            "/api/v1/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 2},
            format="json",
        )
        assert add_res.status_code == status.HTTP_201_CREATED
        assert Decimal(add_res.data["cart"]["subtotal"]) == Decimal("64000.00")

        now = timezone.now()
        Coupon.objects.create(
            code="SOLIN15",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("15.00"),
            min_order_amount=Decimal("50000.00"),
            valid_from=now - timedelta(days=1),
            valid_until=now + timedelta(days=7),
            is_active=True,
        )
        Coupon.objects.create(
            code="EXPIRED10",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("10.00"),
            valid_from=now - timedelta(days=10),
            valid_until=now - timedelta(days=1),
            is_active=True,
        )

        # Expired coupon rejected
        exp_res = self.client.post(
            "/api/v1/cart/coupon/apply/", {"code": "EXPIRED10"}, format="json"
        )
        assert exp_res.status_code == status.HTTP_400_BAD_REQUEST

        # Valid 15% coupon applied (15% of 64,000 = 9,600)
        ok_res = self.client.post(
            "/api/v1/cart/coupon/apply/", {"code": "solin15"}, format="json"
        )
        assert ok_res.status_code == status.HTTP_200_OK
        assert ok_res.data["cart"]["applied_coupon_code"] == "SOLIN15"
        assert Decimal(ok_res.data["cart"]["discount_amount"]) == Decimal("9600.00")

        # Remove coupon
        rem_res = self.client.delete("/api/v1/cart/coupon/")
        assert rem_res.status_code == status.HTTP_200_OK
        assert rem_res.data["cart"]["applied_coupon_code"] == ""
        assert Decimal(rem_res.data["cart"]["discount_amount"]) == Decimal("0.00")

    def test_checkout_ignores_tampered_totals_reserves_stock_and_creates_order(self):
        inv = Inventory.objects.get(variant=self.variant)
        inv.quantity_on_hand = 5
        inv.quantity_reserved = 0
        inv.save()

        now = timezone.now()
        coupon = Coupon.objects.create(
            code="GLOW5000",
            discount_type=Coupon.DiscountType.FIXED_AMOUNT,
            discount_value=Decimal("5000.00"),
            min_order_amount=Decimal("20000.00"),
            valid_from=now - timedelta(days=1),
            valid_until=now + timedelta(days=5),
            is_active=True,
        )

        self.client.post(
            "/api/v1/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 3},
            format="json",
        )

        # Checkout preview validates prices & express shipping (6,000 KRW)
        prev_res = self.client.post(
            "/api/v1/checkout/preview/",
            {"shipping_method": "EXPRESS", "coupon_code": "GLOW5000"},
            format="json",
        )
        assert prev_res.status_code == status.HTTP_200_OK
        # 3 * 32,000 = 96,000 - 5,000 + 6,000 express = 97,000 KRW
        assert Decimal(prev_res.data["summary"]["grand_total"]) == Decimal("97000.00")

        # Malicious client attempts to tamper subtotal, shipping_fee, and grand_total
        tampered_payload = {
            **SHIPPING_PAYLOAD,
            "coupon_code": "GLOW5000",
            "subtotal_amount": "1.00",
            "shipping_fee": "0.00",
            "grand_total": "1.00",
        }
        create_res = self.client.post(
            "/api/v1/checkout/orders/", tampered_payload, format="json"
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        order_data = create_res.data["order"]
        assert Decimal(order_data["subtotal_amount"]) == Decimal("96000.00")
        assert Decimal(order_data["discount_amount"]) == Decimal("5000.00")
        assert Decimal(order_data["shipping_fee"]) == Decimal("6000.00")
        assert Decimal(order_data["grand_total"]) == Decimal("97000.00")
        assert order_data["status"] == Order.Status.PENDING_PAYMENT
        assert create_res.data["selected_payment_method"] == "GOOGLE_PAY"

        # Inventory reserved atomically (3 reserved, 2 left available)
        inv.refresh_from_db()
        assert inv.quantity_reserved == 3
        assert inv.available_quantity == 2

        # Coupon usage recorded, address saved, cart emptied
        coupon.refresh_from_db()
        assert coupon.times_used == 1
        assert CouponUsage.objects.filter(coupon=coupon, user=self.user).exists()
        assert Address.objects.filter(user=self.user, city="Seoul").exists()
        assert self.client.get("/api/v1/cart/").data["cart"]["item_count"] == 0

        # Another customer cannot overbook remaining 2 units
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_user)
        over_res = other_client.post(
            "/api/v1/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 3},
            format="json",
        )
        assert over_res.status_code == status.HTTP_400_BAD_REQUEST

        # Other customer cannot view or cancel user's order
        order_num = order_data["order_number"]
        assert other_client.get(f"/api/v1/orders/{order_num}/").status_code == status.HTTP_404_NOT_FOUND
        assert other_client.post(f"/api/v1/orders/{order_num}/cancel/").status_code == status.HTTP_400_BAD_REQUEST

        # Owner cancels unpaid order -> reserved inventory released back to 5 available!
        cancel_res = self.client.post(f"/api/v1/orders/{order_num}/cancel/")
        assert cancel_res.status_code == status.HTTP_200_OK
        assert cancel_res.data["order"]["status"] == Order.Status.CANCELLED
        inv.refresh_from_db()
        assert inv.quantity_reserved == 0
        assert inv.available_quantity == 5

    def test_frontend_gateway_serves_cart_checkout_and_orders_pages(self):
        pub = APIClient()
        for path in ("/cart.html", "/checkout.html", "/orders.html"):
            res = pub.get(path)
            assert res.status_code == status.HTTP_200_OK, path
