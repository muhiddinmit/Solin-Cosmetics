"""
Official Stripe PaymentIntents Provider (Powers Credit/Debit Card Entry & Google Pay).
- Handles zero-decimal currencies (`krw`, `jpy`) vs 2-decimal currencies (`usd`, `eur`) accurately.
- Never touches raw PANs or CVVs; Stripe.js Payment Element / Express Checkout handles tokenization.
- Verifies webhook signatures with `stripe.Webhook.construct_event`.
"""
from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

import stripe
from django.conf import settings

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

ZERO_DECIMAL_CURRENCIES = {"krw", "jpy", "vnd", "clp"}


def _as_dict(obj: Any) -> dict[str, Any]:
    """Converts Stripe SDK v8+/v17 StripeObject instances (or plain dicts) to standard dicts."""
    if isinstance(obj, dict):
        return obj
    if hasattr(obj, "to_dict_recursive"):
        return obj.to_dict_recursive()
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return dict(obj)


def to_stripe_minor_units(amount: Decimal, currency: str) -> int:
    curr = currency.lower()
    if curr in ZERO_DECIMAL_CURRENCIES:
        return int(amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return int((amount * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def from_stripe_minor_units(minor: int, currency: str) -> Decimal:
    curr = currency.lower()
    if curr in ZERO_DECIMAL_CURRENCIES:
        return Decimal(minor).quantize(Decimal("0.01"))
    return (Decimal(minor) / Decimal("100")).quantize(Decimal("0.01"))


class StripePaymentProvider(BasePaymentProvider):
    provider_code = "STRIPE"

    def is_configured(self) -> bool:
        return bool(settings.STRIPE_SECRET_KEY and settings.STRIPE_PUBLIC_KEY)

    def _ensure_configured(self) -> None:
        if not self.is_configured():
            raise PaymentGatewayNotConfiguredError(
                "Stripe (Card & Google Pay) is not configured. Add STRIPE_PUBLIC_KEY and STRIPE_SECRET_KEY to `.env`."
            )

    def _resolve_settlement_amount(self, order) -> tuple[str, Decimal, int]:
        target_curr = (settings.STRIPE_SETTLEMENT_CURRENCY or "krw").lower()
        if target_curr == order.currency.lower():
            settlement_dec = order.grand_total.quantize(Decimal("0.01"))
        else:
            rate = WebsiteSettings.get_solo().krw_to_usd_rate
            settlement_dec = (order.grand_total * rate).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if settlement_dec < Decimal("0.50"):
                settlement_dec = Decimal("0.50")
        minor = to_stripe_minor_units(settlement_dec, target_curr)
        return target_curr.upper(), settlement_dec, minor

    def initiate_payment(
        self, order, *, payment_method_type: str, return_base_url: str
    ) -> InitiationResult:
        self._ensure_configured()
        settlement_curr, settlement_dec, minor_amount = self._resolve_settlement_amount(order)

        try:
            intent = stripe.PaymentIntent.create(
                api_key=settings.STRIPE_SECRET_KEY,
                amount=minor_amount,
                currency=settlement_curr.lower(),
                automatic_payment_methods={"enabled": True},
                description=f"Solin Cosmetics Order {order.order_number}",
                receipt_email=order.recipient_email,
                metadata={
                    "order_number": order.order_number,
                    "order_id": str(order.id),
                    "preferred_wallet": payment_method_type,
                },
            )
        except stripe.StripeError as exc:
            raise PaymentGatewayError(
                getattr(exc, "user_message", None) or "Unable to initialize Stripe payment session."
            ) from exc

        intent = _as_dict(intent)
        intent_id = intent["id"]
        return InitiationResult(
            provider=self.provider_code,
            provider_order_id=f"stripe_{order.order_number}_{intent_id[-8:]}",
            provider_payment_key=intent_id,
            settlement_currency=settlement_curr,
            settlement_amount=settlement_dec,
            client_config={
                "public_key": settings.STRIPE_PUBLIC_KEY,
                "client_secret": intent["client_secret"],
                "payment_intent_id": intent_id,
                "currency": settlement_curr.lower(),
                "amount_minor": minor_amount,
                "preferred_method": payment_method_type,
                "return_url": f"{return_base_url}/checkout-result.html?provider=stripe&order={order.order_number}",
            },
            raw_payload={"id": intent_id, "status": intent["status"]},
        )

    def confirm_payment(
        self, payment, *, confirmation_data: dict[str, Any]
    ) -> ConfirmationResult:
        self._ensure_configured()
        pi_id = (
            confirmation_data.get("payment_intent_id")
            or confirmation_data.get("payment_key")
            or payment.provider_payment_key
        )
        if not pi_id:
            raise PaymentGatewayError("Missing Stripe PaymentIntent identifier.")

        try:
            intent = stripe.PaymentIntent.retrieve(
                pi_id,
                api_key=settings.STRIPE_SECRET_KEY,
                expand=["latest_charge"],
            )
        except stripe.StripeError as exc:
            raise PaymentGatewayError("Unable to verify Stripe PaymentIntent.") from exc

        intent = _as_dict(intent)
        meta_order = (intent.get("metadata") or {}).get("order_number", "")
        if meta_order and meta_order != payment.order.order_number:
            raise PaymentGatewayError("PaymentIntent order mismatch detected.")

        expected_minor = to_stripe_minor_units(
            payment.settlement_amount, payment.settlement_currency
        )
        if int(intent.get("amount", 0)) != expected_minor:
            raise PaymentGatewayError("PaymentIntent amount mismatch detected.")

        pi_status = intent.get("status")
        charge = intent.get("latest_charge")
        receipt_url = ""
        method_detail = "Stripe Card / Wallet"
        if isinstance(charge, dict):
            receipt_url = charge.get("receipt_url") or ""
            pm_details = charge.get("payment_method_details") or {}
            card = pm_details.get("card") or {}
            wallet = (card.get("wallet") or {}).get("type")
            brand = (card.get("brand") or "").upper()
            last4 = card.get("last4") or ""
            if wallet:
                method_detail = f"{wallet.replace('_', ' ').title()} ({brand} •••• {last4})".strip()
            elif last4:
                method_detail = f"{brand} •••• {last4}".strip()

        if pi_status == "succeeded":
            return ConfirmationResult(
                succeeded=True,
                provider_payment_key=pi_id,
                method_detail=method_detail,
                receipt_url=receipt_url,
                raw_payload={"id": pi_id, "status": pi_status},
            )

        last_err = intent.get("last_payment_error") or {}
        return ConfirmationResult(
            succeeded=False,
            provider_payment_key=pi_id,
            failure_code=str(last_err.get("code") or pi_status or "incomplete"),
            failure_message=str(
                last_err.get("message") or f"Payment status is '{pi_status}'."
            ),
            raw_payload={"id": pi_id, "status": pi_status},
        )

    def refund_payment(
        self, payment, *, refund_settlement_amount: Decimal, reason: str = ""
    ) -> RefundResult:
        self._ensure_configured()
        if not payment.provider_payment_key:
            raise PaymentGatewayError("Cannot refund Stripe payment without PaymentIntent ID.")

        minor = to_stripe_minor_units(
            refund_settlement_amount, payment.settlement_currency
        )
        try:
            refund = stripe.Refund.create(
                api_key=settings.STRIPE_SECRET_KEY,
                payment_intent=payment.provider_payment_key,
                amount=minor,
                metadata={"order_number": payment.order.order_number, "reason_note": reason[:200]},
            )
        except stripe.StripeError as exc:
            raise PaymentGatewayError(
                getattr(exc, "user_message", None) or "Stripe refund request failed."
            ) from exc

        refund = _as_dict(refund)
        return RefundResult(
            succeeded=refund.get("status") in {"succeeded", "pending"},
            refund_reference=refund["id"],
            refunded_settlement_amount=from_stripe_minor_units(
                int(refund["amount"]), payment.settlement_currency
            ),
            raw_payload={"id": refund["id"], "status": refund.get("status")},
        )

    def verify_and_parse_webhook(
        self, *, raw_body: bytes, headers: dict[str, str]
    ) -> ParsedWebhookEvent:
        if not settings.STRIPE_WEBHOOK_SECRET:
            raise PaymentGatewayNotConfiguredError("STRIPE_WEBHOOK_SECRET is not configured.")

        sig_header = headers.get("Stripe-Signature") or headers.get("HTTP_STRIPE_SIGNATURE") or ""
        if not sig_header:
            raise WebhookSignatureError("Missing Stripe-Signature header.")

        try:
            event = stripe.Webhook.construct_event(
                payload=raw_body,
                sig_header=sig_header,
                secret=settings.STRIPE_WEBHOOK_SECRET,
            )
        except (ValueError, stripe.SignatureVerificationError) as exc:
            raise WebhookSignatureError("Stripe webhook signature verification failed.") from exc

        event = _as_dict(event)
        event_id = event["id"]
        event_type = event["type"]
        obj = (event.get("data") or {}).get("object") or {}
        metadata = obj.get("metadata") or {}
        order_number = metadata.get("order_number", "")
        pi_key = obj.get("id", "") if event_type.startswith("payment_intent.") else obj.get("payment_intent", "")

        action = "IGNORED"
        fail_code = ""
        fail_msg = ""
        if event_type == "payment_intent.succeeded":
            action = "SUCCEEDED"
        elif event_type == "payment_intent.payment_failed":
            action = "FAILED"
            err = obj.get("last_payment_error") or {}
            fail_code = str(err.get("code") or "payment_failed")
            fail_msg = str(err.get("message") or "Stripe payment failed.")
        elif event_type == "charge.refunded":
            action = "REFUNDED"

        return ParsedWebhookEvent(
            external_event_id=event_id,
            event_type=event_type,
            normalized_action=action,
            order_number=order_number,
            provider_payment_key=str(pi_key or ""),
            failure_code=fail_code,
            failure_message=fail_msg,
            sanitized_payload={"event_id": event_id, "type": event_type},
        )
