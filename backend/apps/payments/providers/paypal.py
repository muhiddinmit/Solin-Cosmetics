"""
Official PayPal Orders v2 REST Provider.
- Supports `PAYPAL_MODE=sandbox` and `PAYPAL_MODE=live`.
- Caches OAuth2 client-credentials access token in Django cache / Redis.
- Verifies webhooks cryptographically via PayPal's `/v1/notifications/verify-webhook-signature`.
"""
from __future__ import annotations

import json
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import requests
from django.conf import settings
from django.core.cache import cache

from apps.cms.models import WebsiteSettings
from .base import (
    BasePaymentProvider,
    ConfirmationResult,
    InitiationResult,
    ParsedWebhookEvent,
    PaymentGatewayError,
    PaymentGatewayNotConfiguredError,
    RefundResult,
    WebhookSignatureError,
)

HTTP_TIMEOUT = 15


class PayPalPaymentProvider(BasePaymentProvider):
    provider_code = "PAYPAL"

    @property
    def api_base(self) -> str:
        if settings.PAYPAL_MODE == "live":
            return "https://api-m.paypal.com"
        return "https://api-m.sandbox.paypal.com"

    def is_configured(self) -> bool:
        return bool(settings.PAYPAL_CLIENT_ID and settings.PAYPAL_CLIENT_SECRET)

    def _ensure_configured(self) -> None:
        if not self.is_configured():
            raise PaymentGatewayNotConfiguredError(
                "PayPal is not configured. Add PAYPAL_CLIENT_ID and PAYPAL_CLIENT_SECRET to `.env`."
            )

    def _get_access_token(self) -> str:
        self._ensure_configured()
        cache_key = f"paypal_oauth_token:{settings.PAYPAL_MODE}"
        cached = cache.get(cache_key)
        if cached:
            return cached

        res = requests.post(
            f"{self.api_base}/v1/oauth2/token",
            auth=(settings.PAYPAL_CLIENT_ID, settings.PAYPAL_CLIENT_SECRET),
            data={"grant_type": "client_credentials"},
            headers={"Accept": "application/json"},
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code != 200:
            raise PaymentGatewayError("Failed to authenticate with PayPal API.")

        body = res.json()
        token = body["access_token"]
        ttl = max(60, int(body.get("expires_in", 3000)) - 120)
        cache.set(cache_key, token, timeout=ttl)
        return token

    def _resolve_settlement_amount(self, order) -> tuple[str, Decimal]:
        curr = (settings.PAYPAL_SETTLEMENT_CURRENCY or "USD").upper()
        if curr == order.currency.upper():
            return curr, order.grand_total.quantize(Decimal("0.01"))
        rate = WebsiteSettings.get_solo().krw_to_usd_rate
        usd = (order.grand_total * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return curr, max(Decimal("1.00"), usd)

    def initiate_payment(
        self, order, *, payment_method_type: str, return_base_url: str
    ) -> InitiationResult:
        access_token = self._get_access_token()
        curr, settlement_dec = self._resolve_settlement_amount(order)

        return_url = f"{return_base_url}/checkout-result.html?provider=paypal&order={order.order_number}"
        cancel_url = f"{return_base_url}/checkout-result.html?provider=paypal&order={order.order_number}&cancelled=1"

        res = requests.post(
            f"{self.api_base}/v2/checkout/orders",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={
                "intent": "CAPTURE",
                "purchase_units": [
                    {
                        "reference_id": order.order_number,
                        "custom_id": order.order_number,
                        "description": f"Solin Cosmetics Order {order.order_number}",
                        "amount": {
                            "currency_code": curr,
                            "value": f"{settlement_dec:.2f}",
                        },
                    }
                ],
                "application_context": {
                    "brand_name": "Solin Cosmetics",
                    "user_action": "PAY_NOW",
                    "return_url": return_url,
                    "cancel_url": cancel_url,
                },
            },
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code not in {200, 201}:
            raise PaymentGatewayError("Unable to create PayPal checkout order.")

        body = res.json()
        paypal_order_id = body["id"]
        approval_url = next(
            (lnk["href"] for lnk in body.get("links", []) if lnk.get("rel") == "approve"),
            "",
        )
        return InitiationResult(
            provider=self.provider_code,
            provider_order_id=paypal_order_id,
            provider_payment_key=paypal_order_id,
            settlement_currency=curr,
            settlement_amount=settlement_dec,
            client_config={
                "client_id": settings.PAYPAL_CLIENT_ID,
                "paypal_order_id": paypal_order_id,
                "approval_url": approval_url,
                "currency": curr,
                "amount": f"{settlement_dec:.2f}",
            },
            raw_payload={"id": paypal_order_id, "status": body.get("status")},
        )

    def confirm_payment(
        self, payment, *, confirmation_data: dict[str, Any]
    ) -> ConfirmationResult:
        access_token = self._get_access_token()
        paypal_order_id = (
            confirmation_data.get("paypal_order_id")
            or confirmation_data.get("token")
            or payment.provider_order_id
        )
        if not paypal_order_id or paypal_order_id != payment.provider_order_id:
            raise PaymentGatewayError("PayPal order identifier mismatch.")

        res = requests.post(
            f"{self.api_base}/v2/checkout/orders/{paypal_order_id}/capture",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            timeout=HTTP_TIMEOUT,
        )
        body = res.json() if res.content else {}
        if res.status_code not in {200, 201}:
            return ConfirmationResult(
                succeeded=False,
                provider_payment_key=paypal_order_id,
                failure_code=str(body.get("name") or f"HTTP_{res.status_code}"),
                failure_message=str(body.get("message") or "PayPal capture failed."),
                raw_payload={"id": paypal_order_id, "error": body.get("name", "")},
            )

        units = body.get("purchase_units") or []
        captures = ((units[0].get("payments") or {}).get("captures") or []) if units else []
        capture = captures[0] if captures else {}
        capture_id = capture.get("id") or paypal_order_id
        captured_amt = Decimal(str((capture.get("amount") or {}).get("value") or "0.00"))
        captured_curr = ((capture.get("amount") or {}).get("currency_code") or "").upper()

        if captured_curr != payment.settlement_currency.upper() or captured_amt != payment.settlement_amount:
            raise PaymentGatewayError("PayPal captured amount mismatch detected.")

        payer_email = ((body.get("payer") or {}).get("email_address") or "").strip()
        if body.get("status") == "COMPLETED":
            return ConfirmationResult(
                succeeded=True,
                provider_payment_key=capture_id,
                method_detail=f"PayPal ({payer_email})" if payer_email else "PayPal Wallet",
                raw_payload={"paypal_order_id": paypal_order_id, "capture_id": capture_id},
            )

        return ConfirmationResult(
            succeeded=False,
            provider_payment_key=capture_id,
            failure_code=str(body.get("status") or "INCOMPLETE"),
            failure_message="PayPal order capture was not completed.",
            raw_payload={"paypal_order_id": paypal_order_id, "status": body.get("status")},
        )

    def refund_payment(
        self, payment, *, refund_settlement_amount: Decimal, reason: str = ""
    ) -> RefundResult:
        access_token = self._get_access_token()
        capture_id = payment.provider_payment_key
        if not capture_id:
            raise PaymentGatewayError("Missing PayPal capture ID for refund.")

        res = requests.post(
            f"{self.api_base}/v2/payments/captures/{capture_id}/refund",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={
                "amount": {
                    "value": f"{refund_settlement_amount:.2f}",
                    "currency_code": payment.settlement_currency.upper(),
                },
                "note_to_payer": (reason or "Solin Cosmetics Order Refund")[:255],
            },
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code not in {200, 201}:
            raise PaymentGatewayError("PayPal refund API rejected the request.")
        body = res.json()
        return RefundResult(
            succeeded=body.get("status") in {"COMPLETED", "PENDING"},
            refund_reference=body["id"],
            refunded_settlement_amount=refund_settlement_amount,
            raw_payload={"id": body["id"], "status": body.get("status")},
        )

    def verify_and_parse_webhook(
        self, *, raw_body: bytes, headers: dict[str, str]
    ) -> ParsedWebhookEvent:
        if not settings.PAYPAL_WEBHOOK_ID:
            raise PaymentGatewayNotConfiguredError("PAYPAL_WEBHOOK_ID is not configured.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebhookSignatureError("Invalid PayPal webhook JSON payload.") from exc

        def _h(name: str) -> str:
            return (
                headers.get(name)
                or headers.get(name.upper())
                or headers.get(f"HTTP_{name.upper().replace('-', '_')}")
                or ""
            )

        access_token = self._get_access_token()
        verify_res = requests.post(
            f"{self.api_base}/v1/notifications/verify-webhook-signature",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={
                "auth_algo": _h("PAYPAL-AUTH-ALGO"),
                "cert_url": _h("PAYPAL-CERT-URL"),
                "transmission_id": _h("PAYPAL-TRANSMISSION-ID"),
                "transmission_sig": _h("PAYPAL-TRANSMISSION-SIG"),
                "transmission_time": _h("PAYPAL-TRANSMISSION-TIME"),
                "webhook_id": settings.PAYPAL_WEBHOOK_ID,
                "webhook_event": payload,
            },
            timeout=HTTP_TIMEOUT,
        )
        if (
            verify_res.status_code != 200
            or verify_res.json().get("verification_status") != "SUCCESS"
        ):
            raise WebhookSignatureError("PayPal webhook cryptographic verification failed.")

        event_id = str(payload.get("id") or "")
        event_type = str(payload.get("event_type") or "")
        resource = payload.get("resource") or {}
        custom_id = str(resource.get("custom_id") or "")
        capture_id = str(resource.get("id") or "")
        supp = ((resource.get("supplementary_data") or {}).get("related_ids") or {})
        pp_order_id = str(supp.get("order_id") or "")

        action = "IGNORED"
        if event_type in {"PAYMENT.CAPTURE.COMPLETED", "CHECKOUT.ORDER.APPROVED"}:
            if event_type == "PAYMENT.CAPTURE.COMPLETED":
                action = "SUCCEEDED"
        elif event_type in {"PAYMENT.CAPTURE.DENIED", "PAYMENT.CAPTURE.DECLINED"}:
            action = "FAILED"
        elif event_type == "PAYMENT.CAPTURE.REFUNDED":
            action = "REFUNDED"

        return ParsedWebhookEvent(
            external_event_id=event_id,
            event_type=event_type,
            normalized_action=action,
            order_number=custom_id,
            provider_order_id=pp_order_id,
            provider_payment_key=capture_id,
            sanitized_payload={"event_id": event_id, "event_type": event_type},
        )
