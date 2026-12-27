"""
Official Toss Payments V1 REST Provider (Prioritized Korean Market Gateway).
- Basic Auth `base64(f"{TOSS_SECRET_KEY}:")` against `https://api.tosspayments.com/v1/payments/*`.
- Strict server-side KRW amount verification BEFORE calling `/confirm`.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import requests
from django.conf import settings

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

TOSS_API_BASE = "https://api.tosspayments.com/v1"
HTTP_TIMEOUT = 15


class TossPaymentsProvider(BasePaymentProvider):
    provider_code = "TOSS"

    def is_configured(self) -> bool:
        return bool(settings.TOSS_CLIENT_KEY and settings.TOSS_SECRET_KEY)

    def _ensure_configured(self) -> None:
        if not self.is_configured():
            raise PaymentGatewayNotConfiguredError(
                "Toss Payments is not configured. Add TOSS_CLIENT_KEY and TOSS_SECRET_KEY to `.env`."
            )

    def _auth_headers(self) -> dict[str, str]:
        self._ensure_configured()
        raw = f"{settings.TOSS_SECRET_KEY}:".encode("utf-8")
        encoded = base64.b64encode(raw).decode("ascii")
        return {
            "Authorization": f"Basic {encoded}",
            "Content-Type": "application/json",
        }

    def initiate_payment(
        self, order, *, payment_method_type: str, return_base_url: str
    ) -> InitiationResult:
        self._ensure_configured()
        krw_int = int(order.grand_total.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        toss_order_id = f"{order.order_number}-{secrets.token_hex(3).upper()}"

        first_item = order.items.first()
        item_count = order.items.count()
        order_name = (
            first_item.product_name_snapshot
            if item_count <= 1 and first_item
            else f"{first_item.product_name_snapshot} & {item_count - 1} more"
            if first_item
            else f"Order {order.order_number}"
        )

        return InitiationResult(
            provider=self.provider_code,
            provider_order_id=toss_order_id,
            provider_payment_key="",
            settlement_currency="KRW",
            settlement_amount=Decimal(krw_int).quantize(Decimal("0.01")),
            client_config={
                "client_key": settings.TOSS_CLIENT_KEY,
                "toss_order_id": toss_order_id,
                "order_name": order_name[:100],
                "amount": krw_int,
                "currency": "KRW",
                "customer_name": order.recipient_name,
                "customer_email": order.recipient_email,
                "success_url": f"{return_base_url}/checkout-result.html?provider=toss&order={order.order_number}",
                "fail_url": f"{return_base_url}/checkout-result.html?provider=toss&order={order.order_number}&failed=1",
            },
            raw_payload={"toss_order_id": toss_order_id, "amount": krw_int},
        )

    def confirm_payment(
        self, payment, *, confirmation_data: dict[str, Any]
    ) -> ConfirmationResult:
        self._ensure_configured()
        payment_key = str(confirmation_data.get("paymentKey") or confirmation_data.get("payment_key") or "").strip()
        toss_order_id = str(confirmation_data.get("orderId") or confirmation_data.get("provider_order_id") or "").strip()
        raw_amount = confirmation_data.get("amount")

        if not payment_key or not toss_order_id or raw_amount is None:
            raise PaymentGatewayError("Missing Toss paymentKey, orderId, or amount.")

        expected_amount = int(payment.settlement_amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if toss_order_id != payment.provider_order_id or int(Decimal(str(raw_amount))) != expected_amount:
            raise PaymentGatewayError(
                "Toss payment verification failed: orderId or KRW amount does not match server record."
            )

        res = requests.post(
            f"{TOSS_API_BASE}/payments/confirm",
            headers=self._auth_headers(),
            json={
                "paymentKey": payment_key,
                "orderId": toss_order_id,
                "amount": expected_amount,
            },
            timeout=HTTP_TIMEOUT,
        )
        body = res.json() if res.content else {}
        if res.status_code != 200 or body.get("status") != "DONE":
            return ConfirmationResult(
                succeeded=False,
                provider_payment_key=payment_key,
                failure_code=str(body.get("code") or f"HTTP_{res.status_code}"),
                failure_message=str(body.get("message") or "Toss payment confirmation failed."),
                raw_payload={"code": body.get("code", "")},
            )

        method = body.get("method") or "Toss Pay"
        receipt_url = ((body.get("receipt") or {}).get("url")) or ""
        return ConfirmationResult(
            succeeded=True,
            provider_payment_key=payment_key,
            method_detail=f"Toss ({method})",
            receipt_url=receipt_url,
            raw_payload={"paymentKey": payment_key, "status": body.get("status")},
        )

    def refund_payment(
        self, payment, *, refund_settlement_amount: Decimal, reason: str = ""
    ) -> RefundResult:
        if not payment.provider_payment_key:
            raise PaymentGatewayError("Missing Toss paymentKey for refund.")

        cancel_krw = int(refund_settlement_amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        res = requests.post(
            f"{TOSS_API_BASE}/payments/{payment.provider_payment_key}/cancel",
            headers=self._auth_headers(),
            json={
                "cancelReason": (reason or "Customer refund processed by administrator")[:200],
                "cancelAmount": cancel_krw,
            },
            timeout=HTTP_TIMEOUT,
        )
        if res.status_code != 200:
            body = res.json() if res.content else {}
            raise PaymentGatewayError(
                body.get("message") or "Toss refund request failed."
            )
        body = res.json()
        cancels = body.get("cancels") or []
        tx_key = cancels[-1].get("transactionKey") if cancels else payment.provider_payment_key
        return RefundResult(
            succeeded=True,
            refund_reference=str(tx_key),
            refunded_settlement_amount=Decimal(cancel_krw).quantize(Decimal("0.01")),
            raw_payload={"status": body.get("status"), "transactionKey": tx_key},
        )

    def verify_and_parse_webhook(
        self, *, raw_body: bytes, headers: dict[str, str]
    ) -> ParsedWebhookEvent:
        if not settings.TOSS_WEBHOOK_SECRET:
            raise PaymentGatewayNotConfiguredError("TOSS_WEBHOOK_SECRET is not configured.")

        sig = (
            headers.get("Toss-Signature")
            or headers.get("HTTP_TOSS_SIGNATURE")
            or headers.get("X-Toss-Signature")
            or headers.get("HTTP_X_TOSS_SIGNATURE")
            or ""
        )
        expected_sig = hmac.new(
            settings.TOSS_WEBHOOK_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()

        if not sig or not hmac.compare_digest(sig.strip(), expected_sig):
            raise WebhookSignatureError("Invalid Toss webhook HMAC signature.")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebhookSignatureError("Invalid Toss webhook JSON.") from exc

        event_type = str(payload.get("eventType") or "PAYMENT_STATUS_CHANGED")
        data = payload.get("data") or payload
        payment_key = str(data.get("paymentKey") or "")
        toss_order_id = str(data.get("orderId") or "")
        toss_status = str(data.get("status") or "").upper()
        tx_key = str(data.get("lastTransactionKey") or payload.get("createdAt") or payment_key)
        external_event_id = f"{payment_key}:{toss_status}:{tx_key}"

        action = "IGNORED"
        if toss_status == "DONE":
            action = "SUCCEEDED"
        elif toss_status in {"ABORTED", "EXPIRED"}:
            action = "FAILED"
        elif toss_status in {"CANCELED", "PARTIAL_CANCELED"}:
            action = "REFUNDED"

        return ParsedWebhookEvent(
            external_event_id=external_event_id,
            event_type=event_type,
            normalized_action=action,
            provider_order_id=toss_order_id,
            provider_payment_key=payment_key,
            sanitized_payload={"eventType": event_type, "status": toss_status},
        )
