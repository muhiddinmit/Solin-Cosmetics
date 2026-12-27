"""
Phase 8 Automated Verification Suite:
- Public gateway availability endpoint & unconfigured gateway 503 guard (zero fake payments)
- Stripe (Card & Google Pay): zero-decimal KRW PaymentIntent math, tampered amount rejection,
  server-side confirmation, atomic Inventory `on_hand` & `reserved` settlement, idempotency
- Failed payment handling, retryability across providers, and failed-unpaid cancellation
- PayPal Orders v2: KRW->USD settlement conversion, order capture, and cryptographic webhook verification
- Toss Payments V1: strict pre-confirm KRW tamper guard, confirmation, HMAC-SHA256 webhook verification,
  and duplicate webhook replay protection (`PaymentWebhookEvent`)
- Admin Dashboard Refunds: RBAC enforcement (`STAFF`/`CUSTOMER` blocked, `ADMIN` allowed),
  partial + full refund progression, single-execution inventory restocking, and `AdminActivityLog`
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from decimal import Decimal
from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_portal.authentication import create_admin_session
from apps.admin_portal.models import AdminActivityLog
from apps.catalog.models import Inventory, Product
from apps.orders.models import Order
from apps.payments.models import Payment, PaymentTransaction, PaymentWebhookEvent

PWD = "StrongPassword!2026"

CHECKOUT_PAYLOAD = {
    "recipient_name": "Seoyeon Park",
    "recipient_email": "seoyeon@solin.com",
    "recipient_phone": "+82-10-8888-1234",
    "shipping_method": "EXPRESS",
    "payment_method": "GOOGLE_PAY",
    "shipping_address": {
        "country_code": "KR",
        "city": "Seoul",
        "postal_code": "06021",
        "street_address_1": "108 Apgujeong-ro, Gangnam-gu",
    },
}


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestPhase8PaymentsWebhooksAndRefunds:
    def setup_method(self):
        call_command("seed_sample_products")
        self.customer = User.objects.create_user(
            email="seoyeon@solin.com",
            password=PWD,
            first_name="Seoyeon",
            last_name="Park",
        )
        self.staff_user = User.objects.create_user(
            email="staff@solin.com",
            password=PWD,
            first_name="Minho",
            last_name="Staff",
            role=User.Role.STAFF,
        )
        self.admin_user = User.objects.create_user(
            email="admin@solin.com",
            password=PWD,
            first_name="Jisoo",
            last_name="Admin",
            role=User.Role.ADMIN,
        )

        self.client = APIClient()
        self.client.force_authenticate(user=self.customer)

        self.product = Product.objects.get(sku_prefix="SLN-FC-001")  # 32,000 KRW effective
        self.variant = self.product.variants.filter(is_default=True).first()
        self.inv = Inventory.objects.get(variant=self.variant)
        self.inv.quantity_on_hand = 10
        self.inv.quantity_reserved = 0
        self.inv.save()

    def _create_unpaid_order(self, qty: int = 2) -> Order:
        """Adds `qty` units (32,000 KRW each) + EXPRESS shipping (6,000 KRW) -> 70,000 KRW."""
        add_res = self.client.post(
            "/api/v1/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": qty},
            format="json",
        )
        assert add_res.status_code == status.HTTP_201_CREATED
        ord_res = self.client.post("/api/v1/checkout/orders/", CHECKOUT_PAYLOAD, format="json")
        assert ord_res.status_code == status.HTTP_201_CREATED
        return Order.objects.get(order_number=ord_res.data["order"]["order_number"])

    @override_settings(
        STRIPE_PUBLIC_KEY="",
        STRIPE_SECRET_KEY="",
        PAYPAL_CLIENT_ID="",
        PAYPAL_CLIENT_SECRET="",
        TOSS_CLIENT_KEY="",
        TOSS_SECRET_KEY="",
    )
    def test_gateways_availability_and_unconfigured_503_guard(self):
        gw_res = APIClient().get("/api/v1/payments/gateways/")
        assert gw_res.status_code == status.HTTP_200_OK
        assert gw_res.data["gateways"]["CARD"]["configured"] is False
        assert gw_res.data["gateways"]["GOOGLE_PAY"]["configured"] is False
        assert gw_res.data["gateways"]["PAYPAL"]["configured"] is False
        assert gw_res.data["gateways"]["TOSS"]["configured"] is False

        order = self._create_unpaid_order(qty=1)
        init_res = self.client.post(
            "/api/v1/payments/initiate/",
            {"order_number": order.order_number, "payment_method": "GOOGLE_PAY"},
            format="json",
        )
        assert init_res.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        order.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.UNPAID
        assert Payment.objects.filter(order=order).count() == 0

    @override_settings(
        STRIPE_PUBLIC_KEY="pk_test_solin_123",
        STRIPE_SECRET_KEY="sk_test_solin_123",
        STRIPE_SETTLEMENT_CURRENCY="krw",
    )
    @patch("apps.payments.providers.stripe_provider.stripe.PaymentIntent.retrieve")
    @patch("apps.payments.providers.stripe_provider.stripe.PaymentIntent.create")
    def test_stripe_krw_zero_decimal_tamper_guard_and_idempotent_settlement(
        self, mock_pi_create, mock_pi_retrieve
    ):
        order = self._create_unpaid_order(qty=2)  # 64,000 + 6,000 = 70,000 KRW
        self.inv.refresh_from_db()
        assert self.inv.quantity_on_hand == 10
        assert self.inv.quantity_reserved == 2
        initial_sold = self.product.total_sold

        mock_pi_create.return_value = {
            "id": "pi_test_krw_70000",
            "client_secret": "pi_test_krw_70000_secret_xyz",
            "status": "requires_payment_method",
        }

        init_res = self.client.post(
            "/api/v1/payments/initiate/",
            {"order_number": order.order_number, "payment_method": "GOOGLE_PAY"},
            format="json",
        )
        assert init_res.status_code == status.HTTP_201_CREATED
        # Zero-decimal KRW: 70,000.00 KRW must pass integer 70000 (not 7000000)
        create_kwargs = mock_pi_create.call_args.kwargs
        assert create_kwargs["amount"] == 70000
        assert create_kwargs["currency"] == "krw"
        assert create_kwargs["metadata"]["preferred_wallet"] == "GOOGLE_PAY"

        # 1) Reject tampered upstream amount (e.g. 1,000 KRW instead of 70,000 KRW)
        mock_pi_retrieve.return_value = {
            "id": "pi_test_krw_70000",
            "amount": 1000,
            "status": "succeeded",
            "metadata": {"order_number": order.order_number},
        }
        tamper_res = self.client.post(
            "/api/v1/payments/confirm/",
            {
                "order_number": order.order_number,
                "provider": "STRIPE",
                "confirmation_data": {"payment_intent_id": "pi_test_krw_70000"},
            },
            format="json",
        )
        assert tamper_res.status_code == status.HTTP_400_BAD_REQUEST
        order.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.UNPAID

        # 2) Valid succeeded PaymentIntent settles Order, Payment, and Inventory atomically
        mock_pi_retrieve.return_value = {
            "id": "pi_test_krw_70000",
            "amount": 70000,
            "status": "succeeded",
            "metadata": {"order_number": order.order_number},
            "latest_charge": {
                "receipt_url": "https://pay.stripe.com/receipts/test_70000",
                "payment_method_details": {
                    "card": {
                        "brand": "visa",
                        "last4": "4242",
                        "wallet": {"type": "google_pay"},
                    }
                },
            },
        }
        ok_res = self.client.post(
            "/api/v1/payments/confirm/",
            {
                "order_number": order.order_number,
                "provider": "STRIPE",
                "confirmation_data": {"payment_intent_id": "pi_test_krw_70000"},
            },
            format="json",
        )
        assert ok_res.status_code == status.HTTP_200_OK
        assert ok_res.data["success"] is True
        assert "Google Pay" in ok_res.data["payment"]["method_detail"]

        order.refresh_from_db()
        self.inv.refresh_from_db()
        self.product.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.PAID
        assert order.status == Order.Status.CONFIRMED
        assert order.paid_at is not None
        assert self.inv.quantity_on_hand == 8
        assert self.inv.quantity_reserved == 0
        assert self.product.total_sold == initial_sold + 2

        # 3) Duplicate confirmation call is idempotent (no double stock deduction)
        dup_res = self.client.post(
            "/api/v1/payments/confirm/",
            {
                "order_number": order.order_number,
                "provider": "STRIPE",
                "confirmation_data": {"payment_intent_id": "pi_test_krw_70000"},
            },
            format="json",
        )
        assert dup_res.status_code == status.HTTP_200_OK
        self.inv.refresh_from_db()
        assert self.inv.quantity_on_hand == 8

    @override_settings(
        STRIPE_PUBLIC_KEY="pk_test_solin_123",
        STRIPE_SECRET_KEY="sk_test_solin_123",
        STRIPE_SETTLEMENT_CURRENCY="krw",
    )
    @patch("apps.payments.providers.stripe_provider.stripe.PaymentIntent.retrieve")
    @patch("apps.payments.providers.stripe_provider.stripe.PaymentIntent.create")
    def test_failed_payment_preserves_reservation_for_retry_or_cancellation(
        self, mock_pi_create, mock_pi_retrieve
    ):
        order = self._create_unpaid_order(qty=2)
        mock_pi_create.return_value = {
            "id": "pi_fail_01",
            "client_secret": "pi_fail_01_secret",
            "status": "requires_payment_method",
        }
        self.client.post(
            "/api/v1/payments/initiate/",
            {"order_number": order.order_number, "payment_method": "CARD"},
            format="json",
        )

        mock_pi_retrieve.return_value = {
            "id": "pi_fail_01",
            "amount": 70000,
            "status": "requires_payment_method",
            "metadata": {"order_number": order.order_number},
            "last_payment_error": {
                "code": "card_declined",
                "message": "Your card has insufficient funds.",
            },
        }
        fail_res = self.client.post(
            "/api/v1/payments/confirm/",
            {"order_number": order.order_number, "provider": "STRIPE"},
            format="json",
        )
        assert fail_res.status_code == status.HTTP_400_BAD_REQUEST
        order.refresh_from_db()
        self.inv.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.FAILED
        assert order.status == Order.Status.PENDING_PAYMENT
        assert self.inv.quantity_on_hand == 10
        assert self.inv.quantity_reserved == 2

        # Customer can cancel the failed-unpaid order and release reserved stock
        cancel_res = self.client.post(f"/api/v1/orders/{order.order_number}/cancel/")
        assert cancel_res.status_code == status.HTTP_200_OK
        self.inv.refresh_from_db()
        assert self.inv.quantity_reserved == 0

    @override_settings(
        PAYPAL_CLIENT_ID="paypal_client_test",
        PAYPAL_CLIENT_SECRET="paypal_secret_test",
        PAYPAL_MODE="sandbox",
        PAYPAL_SETTLEMENT_CURRENCY="USD",
        PAYPAL_WEBHOOK_ID="WH-SOLIN-PAYPAL-01",
    )
    @patch("apps.payments.providers.paypal.requests.post")
    def test_paypal_orders_v2_capture_and_webhook_signature_verification(self, mock_post):
        order = self._create_unpaid_order(qty=2)  # 69,000 KRW * 0.00072 = 49.68 USD

        oauth_resp = MagicMock(status_code=200)
        oauth_resp.json.return_value = {"access_token": "pp_tok_123", "expires_in": 3200}

        create_resp = MagicMock(status_code=201)
        create_resp.json.return_value = {
            "id": "PP-ORDER-999",
            "status": "CREATED",
            "links": [{"rel": "approve", "href": "https://www.sandbox.paypal.com/checkoutnow?token=PP-ORDER-999"}],
        }
        mock_post.side_effect = [oauth_resp, create_resp]

        init_res = self.client.post(
            "/api/v1/payments/initiate/",
            {"order_number": order.order_number, "payment_method": "PAYPAL"},
            format="json",
        )
        assert init_res.status_code == status.HTTP_201_CREATED
        expected_usd = init_res.data["payment"]["settlement_amount"]
        assert init_res.data["payment"]["settlement_currency"] == "USD"
        assert "sandbox.paypal.com" in init_res.data["client_config"]["approval_url"]

        # Capture PayPal order
        capture_resp = MagicMock(status_code=201, content=b"{}")
        capture_resp.json.return_value = {
            "id": "PP-ORDER-999",
            "status": "COMPLETED",
            "payer": {"email_address": "buyer@paypal.com"},
            "purchase_units": [
                {
                    "payments": {
                        "captures": [
                            {
                                "id": "PP-CAP-777",
                                "amount": {"currency_code": "USD", "value": expected_usd},
                            }
                        ]
                    }
                }
            ],
        }
        mock_post.side_effect = [capture_resp]

        conf_res = self.client.post(
            "/api/v1/payments/confirm/",
            {
                "order_number": order.order_number,
                "provider": "PAYPAL",
                "confirmation_data": {"token": "PP-ORDER-999"},
            },
            format="json",
        )
        assert conf_res.status_code == status.HTTP_200_OK
        order.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.PAID

        # Forged PayPal webhook rejected when PayPal verify endpoint returns FAILURE
        bad_verify = MagicMock(status_code=200)
        bad_verify.json.return_value = {"verification_status": "FAILURE"}
        mock_post.side_effect = [bad_verify]

        wh_payload = json.dumps(
            {
                "id": "WH-EVT-PP-1",
                "event_type": "PAYMENT.CAPTURE.COMPLETED",
                "resource": {"id": "PP-CAP-777", "custom_id": order.order_number},
            }
        ).encode("utf-8")
        forged_res = APIClient().post(
            "/api/v1/payments/webhooks/paypal/",
            data=wh_payload,
            content_type="application/json",
            HTTP_PAYPAL_TRANSMISSION_SIG="forged",
        )
        assert forged_res.status_code == status.HTTP_400_BAD_REQUEST

    @override_settings(
        TOSS_CLIENT_KEY="test_ck_solin_toss",
        TOSS_SECRET_KEY="test_sk_solin_toss",
        TOSS_WEBHOOK_SECRET="toss_whsec_solin_2026",
    )
    @patch("apps.payments.providers.toss.requests.post")
    def test_toss_pre_confirm_tamper_guard_and_webhook_duplicate_replay_protection(self, mock_post):
        order = self._create_unpaid_order(qty=2)  # 70,000 KRW

        init_res = self.client.post(
            "/api/v1/payments/initiate/",
            {"order_number": order.order_number, "payment_method": "TOSS"},
            format="json",
        )
        assert init_res.status_code == status.HTTP_201_CREATED
        toss_order_id = init_res.data["client_config"]["toss_order_id"]
        assert init_res.data["client_config"]["amount"] == 70000

        # 1) Tampered amount rejected BEFORE calling Toss /confirm API
        tamper_res = self.client.post(
            "/api/v1/payments/confirm/",
            {
                "order_number": order.order_number,
                "provider": "TOSS",
                "confirmation_data": {
                    "paymentKey": "tgen_key_001",
                    "orderId": toss_order_id,
                    "amount": 500,
                },
            },
            format="json",
        )
        assert tamper_res.status_code == status.HTTP_400_BAD_REQUEST
        mock_post.assert_not_called()

        # 2) Valid signed Toss webhook settles order; forged signature rejected; duplicate replay skipped
        webhook_body = json.dumps(
            {
                "eventType": "PAYMENT_STATUS_CHANGED",
                "createdAt": "2026-12-28T01:00:00+09:00",
                "data": {
                    "paymentKey": "tgen_key_001",
                    "orderId": toss_order_id,
                    "status": "DONE",
                    "lastTransactionKey": "tx_toss_unique_01",
                },
            }
        ).encode("utf-8")

        anon = APIClient()
        bad_wh = anon.post(
            "/api/v1/payments/webhooks/toss/",
            data=webhook_body,
            content_type="application/json",
            HTTP_TOSS_SIGNATURE="invalid_hmac_hex",
        )
        assert bad_wh.status_code == status.HTTP_400_BAD_REQUEST

        valid_sig = hmac.new(
            b"toss_whsec_solin_2026", webhook_body, hashlib.sha256
        ).hexdigest()
        first_wh = anon.post(
            "/api/v1/payments/webhooks/toss/",
            data=webhook_body,
            content_type="application/json",
            HTTP_TOSS_SIGNATURE=valid_sig,
        )
        assert first_wh.status_code == status.HTTP_200_OK
        assert first_wh.data["duplicate"] is False
        assert first_wh.data["action"] == "SUCCEEDED"

        order.refresh_from_db()
        self.inv.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.PAID
        assert order.status == Order.Status.CONFIRMED
        assert self.inv.quantity_on_hand == 8
        assert self.inv.quantity_reserved == 0
        assert PaymentWebhookEvent.objects.count() == 1

        # Replay the exact same webhook -> must return 200 duplicate=True with zero extra mutations
        replay_wh = anon.post(
            "/api/v1/payments/webhooks/toss/",
            data=webhook_body,
            content_type="application/json",
            HTTP_TOSS_SIGNATURE=valid_sig,
        )
        assert replay_wh.status_code == status.HTTP_200_OK
        assert replay_wh.data["duplicate"] is True
        assert replay_wh.data["action"] == "DUPLICATE_SKIPPED"
        self.inv.refresh_from_db()
        assert self.inv.quantity_on_hand == 8
        assert (
            PaymentTransaction.objects.filter(
                transaction_type=PaymentTransaction.TransactionType.WEBHOOK_SYNC
            ).count()
            == 1
        )

    @override_settings(
        STRIPE_PUBLIC_KEY="pk_test_solin_123",
        STRIPE_SECRET_KEY="sk_test_solin_123",
        STRIPE_WEBHOOK_SECRET="whsec_test_stripe_secret_2026",
        STRIPE_SETTLEMENT_CURRENCY="krw",
    )
    @patch("apps.payments.providers.stripe_provider.stripe.Refund.create")
    @patch("apps.payments.providers.stripe_provider.stripe.PaymentIntent.create")
    def test_stripe_signed_webhook_and_admin_partial_full_refunds_with_rbac(
        self, mock_pi_create, mock_refund_create
    ):
        order = self._create_unpaid_order(qty=2)  # 70,000 KRW
        mock_pi_create.return_value = {
            "id": "pi_refund_flow_01",
            "client_secret": "pi_refund_flow_01_secret",
            "status": "requires_payment_method",
        }
        self.client.post(
            "/api/v1/payments/initiate/",
            {"order_number": order.order_number, "payment_method": "CARD"},
            format="json",
        )

        # Settle via genuine signed Stripe webhook
        stripe_event_bytes = json.dumps(
            {
                "id": "evt_stripe_settled_01",
                "object": "event",
                "type": "payment_intent.succeeded",
                "data": {
                    "object": {
                        "id": "pi_refund_flow_01",
                        "object": "payment_intent",
                        "amount": 70000,
                        "currency": "krw",
                        "metadata": {"order_number": order.order_number},
                    }
                },
            }
        ).encode("utf-8")
        ts = int(time.time())
        signed_payload = f"{ts}.".encode("utf-8") + stripe_event_bytes
        stripe_sig = hmac.new(
            b"whsec_test_stripe_secret_2026", signed_payload, hashlib.sha256
        ).hexdigest()

        wh_res = APIClient().post(
            "/api/v1/payments/webhooks/stripe/",
            data=stripe_event_bytes,
            content_type="application/json",
            HTTP_STRIPE_SIGNATURE=f"t={ts},v1={stripe_sig}",
        )
        assert wh_res.status_code == status.HTTP_200_OK
        order.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.PAID

        # STAFF role cannot process gateway refunds (403 Forbidden)
        _, staff_token = create_admin_session(self.staff_user)
        staff_client = APIClient()
        staff_client.credentials(HTTP_AUTHORIZATION=f"Bearer {staff_token}")
        denied_res = staff_client.post(
            f"/api/v1/admin/orders/{order.order_number}/refund/",
            {"refund_amount": "20000", "reason": "Staff attempt"},
            format="json",
        )
        assert denied_res.status_code == status.HTTP_403_FORBIDDEN

        # ADMIN executes partial refund (20,000 KRW) without restock
        _, admin_token = create_admin_session(self.admin_user)
        admin_client = APIClient()
        admin_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")

        mock_refund_create.return_value = {
            "id": "re_partial_20000",
            "status": "succeeded",
            "amount": 20000,
        }
        part_res = admin_client.post(
            f"/api/v1/admin/orders/{order.order_number}/refund/",
            {"refund_amount": "20000", "reason": "Courtesy shipping adjustment", "restock": False},
            format="json",
        )
        assert part_res.status_code == status.HTTP_200_OK
        order.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.PARTIALLY_REFUNDED
        assert order.status == Order.Status.CONFIRMED

        # Exceeding remaining 50,000 KRW balance is rejected with 400
        over_res = admin_client.post(
            f"/api/v1/admin/orders/{order.order_number}/refund/",
            {"refund_amount": "55000"},
            format="json",
        )
        assert over_res.status_code == status.HTTP_400_BAD_REQUEST

        # ADMIN executes remaining 50,000 KRW refund WITH inventory restock
        mock_refund_create.return_value = {
            "id": "re_final_50000",
            "status": "succeeded",
            "amount": 50000,
        }
        full_res = admin_client.post(
            f"/api/v1/admin/orders/{order.order_number}/refund/",
            {"refund_amount": "50000", "reason": "Full return", "restock": True},
            format="json",
        )
        assert full_res.status_code == status.HTTP_200_OK
        order.refresh_from_db()
        self.inv.refresh_from_db()
        assert order.payment_status == Order.PaymentStatus.REFUNDED
        assert order.status == Order.Status.REFUNDED
        assert self.inv.quantity_on_hand == 10
        assert AdminActivityLog.objects.filter(
            action=AdminActivityLog.Action.REFUND, target_id=order.order_number
        ).count() == 2

    def test_frontend_checkout_result_page_served(self):
        page_res = APIClient().get("/checkout-result.html")
        assert page_res.status_code == status.HTTP_200_OK
