"""
Payment Orchestration, Server-Side Verification, Idempotent Webhook Sync,
and Admin Refund Processing Services.

Security & Integrity Guarantees:
- Never simulates successful payments or accepts client-asserted payment status.
- Every confirmation re-queries the upstream payment gateway API and verifies
  exact settlement currency, amount, and order metadata before marking PAID.
- Uses `transaction.atomic()` + deterministic `select_for_update()` locks so
  concurrent redirect confirmations and async webhooks never double-deduct stock.
- Enforces `PaymentWebhookEvent` unique `(provider, external_event_id)` registry
  for duplicate webhook replay protection.
"""
from __future__ import annotations

import hashlib
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.admin_portal.models import AdminActivityLog
from apps.admin_portal.services.audit_service import record_admin_action
from apps.catalog.models import Inventory, Product
from apps.orders.models import Order, OrderStatusHistory
from .models import Payment, PaymentTransaction, PaymentWebhookEvent
from .providers.base import PaymentGatewayError
from .providers.factory import get_payment_provider, resolve_method_to_provider


@transaction.atomic
def initiate_order_payment(
    user,
    *,
    order_number: str,
    payment_method: str,
    return_base_url: str,
) -> tuple[Payment, dict[str, Any]]:
    """
    Initiates an upstream gateway payment session for an existing unpaid Order.
    Returns `(Payment, client_config)`.
    """
    order = (
        Order.objects.select_for_update()
        .filter(order_number=order_number, user=user)
        .first()
    )
    if not order:
        raise ValidationError({"order_number": "Order not found."})

    if order.payment_status == Order.PaymentStatus.PAID:
        raise ValidationError({"payment": "This order has already been paid."})

    if order.status != Order.Status.PENDING_PAYMENT:
        raise ValidationError(
            {"order": f"Cannot initiate payment for an order in '{order.status}' status."}
        )

    provider, method_type = resolve_method_to_provider(payment_method)

    # Cancel prior unfinished payment sessions on this order before creating a fresh session
    order.payments.filter(
        status__in=[Payment.Status.INITIATED, Payment.Status.REQUIRES_CONFIRMATION]
    ).update(status=Payment.Status.CANCELLED, updated_at=timezone.now())

    init_res = provider.initiate_payment(
        order,
        payment_method_type=method_type,
        return_base_url=(return_base_url or "").rstrip("/"),
    )

    payment = Payment.objects.create(
        order=order,
        provider=init_res.provider,
        payment_method_type=method_type,
        provider_order_id=init_res.provider_order_id,
        provider_payment_key=init_res.provider_payment_key,
        status=Payment.Status.REQUIRES_CONFIRMATION,
        amount=order.grand_total,
        currency=order.currency,
        settlement_currency=init_res.settlement_currency,
        settlement_amount=init_res.settlement_amount,
    )

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=PaymentTransaction.TransactionType.INITIATE,
        amount=init_res.settlement_amount,
        currency=init_res.settlement_currency,
        status=Payment.Status.REQUIRES_CONFIRMATION,
        provider_reference=init_res.provider_payment_key or init_res.provider_order_id,
        sanitized_payload=init_res.raw_payload,
    )

    return payment, init_res.client_config


@transaction.atomic
def settle_succeeded_payment(
    payment_id,
    *,
    provider_payment_key: str = "",
    method_detail: str = "",
    receipt_url: str = "",
    tx_type: str = PaymentTransaction.TransactionType.CONFIRM,
    raw_payload: dict[str, Any] | None = None,
    actor=None,
) -> Payment:
    """
    Atomically transitions Payment -> SUCCEEDED and Order -> PAID / CONFIRMED,
    deducting reserved inventory from `quantity_on_hand` & `quantity_reserved`
    and incrementing `Product.total_sold` exactly once (idempotent).
    """
    payment = (
        Payment.objects.select_for_update()
        .select_related("order")
        .get(pk=payment_id)
    )
    order = Order.objects.select_for_update().get(pk=payment.order_id)

    # Idempotency guard: if already settled, enrich metadata only and never double-deduct stock
    if (
        payment.status in {Payment.Status.SUCCEEDED, Payment.Status.PARTIALLY_REFUNDED, Payment.Status.REFUNDED}
        or order.payment_status in {Order.PaymentStatus.PAID, Order.PaymentStatus.PARTIALLY_REFUNDED, Order.PaymentStatus.REFUNDED}
    ):
        updated_fields = []
        if receipt_url and not payment.receipt_url:
            payment.receipt_url = receipt_url
            updated_fields.append("receipt_url")
        if method_detail and not payment.method_detail:
            payment.method_detail = method_detail
            updated_fields.append("method_detail")
        if updated_fields:
            updated_fields.append("updated_at")
            payment.save(update_fields=updated_fields)
        return payment

    now = timezone.now()
    was_cancelled = order.status == Order.Status.CANCELLED

    items = list(order.items.order_by("variant_id"))
    variant_ids = [it.variant_id for it in items]
    locked_invs = {
        inv.variant_id: inv
        for inv in Inventory.objects.select_for_update()
        .filter(variant_id__in=variant_ids)
        .order_by("variant_id")
    }

    for item in items:
        inv = locked_invs.get(item.variant_id)
        if inv:
            inv.quantity_on_hand = max(0, inv.quantity_on_hand - item.quantity)
            if not was_cancelled:
                inv.quantity_reserved = max(0, inv.quantity_reserved - item.quantity)
            inv.save(update_fields=["quantity_on_hand", "quantity_reserved", "updated_at"])

        Product.objects.filter(pk=item.product_id).update(
            total_sold=F("total_sold") + item.quantity
        )

    payment.status = Payment.Status.SUCCEEDED
    if provider_payment_key:
        payment.provider_payment_key = provider_payment_key
    if method_detail:
        payment.method_detail = method_detail[:120]
    if receipt_url:
        payment.receipt_url = receipt_url[:500]
    payment.failure_code = ""
    payment.failure_message = ""
    payment.confirmed_at = now
    payment.save(
        update_fields=[
            "status",
            "provider_payment_key",
            "method_detail",
            "receipt_url",
            "failure_code",
            "failure_message",
            "confirmed_at",
            "updated_at",
        ]
    )

    prev_order_status = order.status
    order.payment_status = Order.PaymentStatus.PAID
    if order.status in {Order.Status.PENDING_PAYMENT, Order.Status.CANCELLED}:
        order.status = Order.Status.CONFIRMED
    order.paid_at = order.paid_at or now
    order.save(update_fields=["payment_status", "status", "paid_at", "updated_at"])

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=tx_type,
        amount=payment.settlement_amount,
        currency=payment.settlement_currency,
        status=Payment.Status.SUCCEEDED,
        provider_reference=payment.provider_payment_key or payment.provider_order_id,
        sanitized_payload=raw_payload or {},
    )

    OrderStatusHistory.objects.create(
        order=order,
        from_status=prev_order_status,
        to_status=order.status,
        note=f"Payment verified via {payment.provider} ({payment.method_detail or payment.payment_method_type}).",
        changed_by=actor,
    )

    return payment


@transaction.atomic
def record_failed_payment(
    payment_id,
    *,
    provider_payment_key: str = "",
    failure_code: str = "",
    failure_message: str = "",
    tx_type: str = PaymentTransaction.TransactionType.FAILURE,
    raw_payload: dict[str, Any] | None = None,
) -> Payment:
    """
    Records a failed gateway authorization without releasing inventory reservation,
    allowing the customer to retry payment with the same or different method.
    Never downgrades an already-paid order.
    """
    payment = (
        Payment.objects.select_for_update()
        .select_related("order")
        .get(pk=payment_id)
    )
    order = Order.objects.select_for_update().get(pk=payment.order_id)

    if (
        payment.status == Payment.Status.SUCCEEDED
        or order.payment_status == Order.PaymentStatus.PAID
    ):
        return payment

    payment.status = Payment.Status.FAILED
    if provider_payment_key:
        payment.provider_payment_key = provider_payment_key
    payment.failure_code = (failure_code or "payment_failed")[:80]
    payment.failure_message = (failure_message or "Payment was declined by the provider.")[:350]
    payment.save(
        update_fields=[
            "status",
            "provider_payment_key",
            "failure_code",
            "failure_message",
            "updated_at",
        ]
    )

    if order.payment_status != Order.PaymentStatus.PAID:
        order.payment_status = Order.PaymentStatus.FAILED
        order.save(update_fields=["payment_status", "updated_at"])

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=tx_type,
        amount=payment.settlement_amount,
        currency=payment.settlement_currency,
        status=Payment.Status.FAILED,
        provider_reference=payment.provider_payment_key or payment.provider_order_id,
        sanitized_payload=raw_payload
        or {
            "failure_code": payment.failure_code,
            "failure_message": payment.failure_message,
        },
    )
    return payment


def _locate_order_payment(
    order: Order,
    *,
    payment_id: str = "",
    provider_code: str = "",
    confirmation_data: dict[str, Any] | None = None,
) -> Payment:
    data = confirmation_data or {}
    qs = order.payments.all()

    if payment_id:
        match = qs.filter(pk=payment_id).first()
        if match:
            return match

    provider_order_candidates = [
        data.get("orderId"),
        data.get("provider_order_id"),
        data.get("paypal_order_id"),
        data.get("token"),
    ]
    for candidate in provider_order_candidates:
        if candidate:
            match = qs.filter(provider_order_id=str(candidate).strip()).first()
            if match:
                return match

    payment_key_candidates = [
        data.get("payment_intent_id"),
        data.get("payment_intent"),
        data.get("paymentKey"),
        data.get("payment_key"),
    ]
    for candidate in payment_key_candidates:
        if candidate:
            match = qs.filter(provider_payment_key=str(candidate).strip()).first()
            if match:
                return match

    if provider_code:
        match = qs.filter(provider=provider_code.strip().upper()).order_by("-created_at").first()
        if match:
            return match

    match = qs.order_by("-created_at").first()
    if not match:
        raise ValidationError({"payment": "No initiated payment record found for this order."})
    return match


def confirm_order_payment(
    user,
    *,
    order_number: str,
    provider_code: str = "",
    payment_id: str = "",
    confirmation_data: dict[str, Any] | None = None,
) -> Payment:
    """
    Verifies payment status directly against the upstream gateway API and
    synchronizes `Payment`, `Order`, and `Inventory`.
    """
    order = Order.objects.filter(order_number=order_number, user=user).first()
    if not order:
        raise ValidationError({"order_number": "Order not found."})

    payment = _locate_order_payment(
        order,
        payment_id=payment_id,
        provider_code=provider_code,
        confirmation_data=confirmation_data,
    )

    if (
        payment.status == Payment.Status.SUCCEEDED
        and order.payment_status == Order.PaymentStatus.PAID
    ):
        return payment

    provider = get_payment_provider(payment.provider)
    conf_res = provider.confirm_payment(
        payment,
        confirmation_data=confirmation_data or {},
    )

    if conf_res.succeeded:
        return settle_succeeded_payment(
            payment.id,
            provider_payment_key=conf_res.provider_payment_key,
            method_detail=conf_res.method_detail,
            receipt_url=conf_res.receipt_url,
            tx_type=PaymentTransaction.TransactionType.CONFIRM,
            raw_payload=conf_res.raw_payload,
            actor=user,
        )

    return record_failed_payment(
        payment.id,
        provider_payment_key=conf_res.provider_payment_key,
        failure_code=conf_res.failure_code,
        failure_message=conf_res.failure_message,
        tx_type=PaymentTransaction.TransactionType.FAILURE,
        raw_payload=conf_res.raw_payload,
    )


def _match_webhook_payment(provider_code: str, parsed) -> Payment | None:
    qs = Payment.objects.select_related("order").filter(provider=provider_code)
    if parsed.provider_payment_key:
        hit = qs.filter(provider_payment_key=parsed.provider_payment_key).first()
        if hit:
            return hit
    if parsed.provider_order_id:
        hit = qs.filter(provider_order_id=parsed.provider_order_id).first()
        if hit:
            return hit
    if parsed.order_number:
        hit = qs.filter(order__order_number=parsed.order_number).order_by("-created_at").first()
        if hit:
            return hit
    return None


@transaction.atomic
def _sync_webhook_refund(payment_id, parsed) -> Payment:
    payment = (
        Payment.objects.select_for_update()
        .select_related("order")
        .get(pk=payment_id)
    )
    order = Order.objects.select_for_update().get(pk=payment.order_id)

    if payment.status == Payment.Status.REFUNDED and order.payment_status == Order.PaymentStatus.REFUNDED:
        return payment

    # If an admin partial refund already occurred, preserve PARTIALLY_REFUNDED unless not yet marked
    if payment.status != Payment.Status.PARTIALLY_REFUNDED:
        payment.status = Payment.Status.REFUNDED
        payment.refunded_amount = payment.amount
        payment.save(update_fields=["status", "refunded_amount", "updated_at"])

        prev_status = order.status
        order.payment_status = Order.PaymentStatus.REFUNDED
        order.status = Order.Status.REFUNDED
        order.save(update_fields=["payment_status", "status", "updated_at"])

        OrderStatusHistory.objects.create(
            order=order,
            from_status=prev_status,
            to_status=Order.Status.REFUNDED,
            note=f"Refund synchronized from {payment.provider} webhook ({parsed.event_type}).",
        )

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=PaymentTransaction.TransactionType.WEBHOOK_SYNC,
        amount=payment.settlement_amount,
        currency=payment.settlement_currency,
        status=payment.status,
        provider_reference=parsed.external_event_id,
        sanitized_payload=parsed.sanitized_payload,
    )
    return payment


def process_webhook(
    provider_code: str,
    *,
    raw_body: bytes,
    headers: dict[str, str],
) -> dict[str, Any]:
    """
    Verifies cryptographic webhook signature BEFORE opening DB state mutations,
    enforces duplicate replay protection via `PaymentWebhookEvent`, and
    synchronizes payment & order state idempotently.
    """
    provider = get_payment_provider(provider_code)
    parsed = provider.verify_and_parse_webhook(raw_body=raw_body, headers=headers)
    if not parsed.external_event_id:
        raise PaymentGatewayError("Webhook event is missing an external event ID.")

    payload_hash = hashlib.sha256(raw_body).hexdigest()

    with transaction.atomic():
        if PaymentWebhookEvent.objects.filter(
            provider=provider.provider_code,
            external_event_id=parsed.external_event_id,
        ).exists():
            return {
                "received": True,
                "duplicate": True,
                "event_id": parsed.external_event_id,
                "action": "DUPLICATE_SKIPPED",
            }

        try:
            with transaction.atomic():
                webhook_record = PaymentWebhookEvent.objects.create(
                    provider=provider.provider_code,
                    external_event_id=parsed.external_event_id,
                    event_type=parsed.event_type,
                    payload_hash=payload_hash,
                    processing_status="PROCESSING",
                )
        except IntegrityError:
            return {
                "received": True,
                "duplicate": True,
                "event_id": parsed.external_event_id,
                "action": "DUPLICATE_SKIPPED",
            }

        payment = _match_webhook_payment(provider.provider_code, parsed)
        if not payment:
            webhook_record.processing_status = "UNMATCHED"
            webhook_record.save(update_fields=["processing_status"])
            return {
                "received": True,
                "duplicate": False,
                "matched": False,
                "event_id": parsed.external_event_id,
                "action": parsed.normalized_action,
            }

        if parsed.normalized_action == "SUCCEEDED":
            settle_succeeded_payment(
                payment.id,
                provider_payment_key=parsed.provider_payment_key,
                method_detail=parsed.method_detail,
                tx_type=PaymentTransaction.TransactionType.WEBHOOK_SYNC,
                raw_payload=parsed.sanitized_payload,
            )
            webhook_record.processing_status = "PROCESSED_SUCCEEDED"
        elif parsed.normalized_action == "FAILED":
            record_failed_payment(
                payment.id,
                provider_payment_key=parsed.provider_payment_key,
                failure_code=parsed.failure_code,
                failure_message=parsed.failure_message,
                tx_type=PaymentTransaction.TransactionType.WEBHOOK_SYNC,
                raw_payload=parsed.sanitized_payload,
            )
            webhook_record.processing_status = "PROCESSED_FAILED"
        elif parsed.normalized_action == "REFUNDED":
            _sync_webhook_refund(payment.id, parsed)
            webhook_record.processing_status = "PROCESSED_REFUNDED"
        else:
            webhook_record.processing_status = "IGNORED"

        webhook_record.save(update_fields=["processing_status"])
        return {
            "received": True,
            "duplicate": False,
            "matched": True,
            "event_id": parsed.external_event_id,
            "action": parsed.normalized_action,
        }


@transaction.atomic
def process_admin_order_refund(
    admin_user,
    request,
    *,
    order_number: str,
    refund_amount_krw: Decimal | None = None,
    reason: str = "",
    restock: bool = False,
) -> tuple[Order, Payment]:
    """
    Executes a live gateway refund (full or partial) for a paid Order,
    updates Payment & Order state, optionally restocks inventory once,
    and writes immutable PaymentTransaction, OrderStatusHistory, and AdminActivityLog entries.
    """
    order = (
        Order.objects.select_for_update()
        .filter(order_number=order_number)
        .first()
    )
    if not order:
        raise ValidationError({"order_number": "Order not found."})

    payment = (
        order.payments.select_for_update()
        .filter(status__in=[Payment.Status.SUCCEEDED, Payment.Status.PARTIALLY_REFUNDED])
        .order_by("-confirmed_at", "-created_at")
        .first()
    )
    if not payment:
        raise ValidationError(
            {"payment": "No settled payment eligible for refund exists on this order."}
        )

    refundable_krw = (payment.amount - payment.refunded_amount).quantize(Decimal("0.01"))
    if refundable_krw <= Decimal("0.00"):
        raise ValidationError({"refund_amount": "This payment has already been refunded in full."})

    if refund_amount_krw is None or str(refund_amount_krw).strip() == "":
        target_krw = refundable_krw
    else:
        target_krw = Decimal(str(refund_amount_krw)).quantize(Decimal("0.01"))

    if target_krw <= Decimal("0.00"):
        raise ValidationError({"refund_amount": "Refund amount must be greater than zero."})
    if target_krw > refundable_krw:
        raise ValidationError(
            {"refund_amount": f"Refund amount exceeds remaining refundable balance ({refundable_krw} {payment.currency})."}
        )

    # Convert KRW refund amount proportionally into gateway settlement_currency
    if target_krw == refundable_krw and payment.refunded_amount == Decimal("0.00"):
        refund_settlement = payment.settlement_amount
    elif payment.settlement_currency.upper() == payment.currency.upper():
        refund_settlement = target_krw
    else:
        ratio = target_krw / payment.amount
        refund_settlement = (payment.settlement_amount * ratio).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        if refund_settlement <= Decimal("0.00"):
            refund_settlement = Decimal("0.01")

    provider = get_payment_provider(payment.provider)
    refund_res = provider.refund_payment(
        payment,
        refund_settlement_amount=refund_settlement,
        reason=reason,
    )
    if not refund_res.succeeded:
        raise PaymentGatewayError("Upstream payment provider declined the refund request.")

    payment.refunded_amount = (payment.refunded_amount + target_krw).quantize(Decimal("0.01"))
    is_full_refund = payment.refunded_amount >= payment.amount
    payment.status = (
        Payment.Status.REFUNDED if is_full_refund else Payment.Status.PARTIALLY_REFUNDED
    )
    payment.save(update_fields=["refunded_amount", "status", "updated_at"])

    already_restocked = payment.transactions.filter(
        transaction_type=PaymentTransaction.TransactionType.REFUND,
        sanitized_payload__restocked=True,
    ).exists()
    did_restock = False

    if restock and not already_restocked:
        items = list(order.items.order_by("variant_id"))
        variant_ids = [it.variant_id for it in items]
        locked_invs = {
            inv.variant_id: inv
            for inv in Inventory.objects.select_for_update()
            .filter(variant_id__in=variant_ids)
            .order_by("variant_id")
        }
        for item in items:
            inv = locked_invs.get(item.variant_id)
            if inv:
                inv.quantity_on_hand = inv.quantity_on_hand + item.quantity
                inv.save(update_fields=["quantity_on_hand", "updated_at"])
            product = Product.objects.select_for_update().filter(pk=item.product_id).first()
            if product:
                product.total_sold = max(0, product.total_sold - item.quantity)
                product.save(update_fields=["total_sold", "updated_at"])
        did_restock = True

    tx_payload = dict(refund_res.raw_payload or {})
    tx_payload["refund_krw"] = str(target_krw)
    tx_payload["restocked"] = did_restock
    if reason:
        tx_payload["reason"] = reason[:200]

    PaymentTransaction.objects.create(
        payment=payment,
        transaction_type=PaymentTransaction.TransactionType.REFUND,
        amount=refund_res.refunded_settlement_amount,
        currency=payment.settlement_currency,
        status=payment.status,
        provider_reference=refund_res.refund_reference,
        sanitized_payload=tx_payload,
    )

    prev_order_status = order.status
    order.payment_status = (
        Order.PaymentStatus.REFUNDED
        if is_full_refund
        else Order.PaymentStatus.PARTIALLY_REFUNDED
    )
    if is_full_refund:
        order.status = Order.Status.REFUNDED
    order.save(update_fields=["payment_status", "status", "updated_at"])

    note_parts = [
        f"{'Full' if is_full_refund else 'Partial'} refund of {target_krw} {payment.currency} processed via {payment.provider} (ref {refund_res.refund_reference})."
    ]
    if did_restock:
        note_parts.append("Inventory restocked.")
    if reason:
        note_parts.append(f"Reason: {reason[:140]}")

    OrderStatusHistory.objects.create(
        order=order,
        from_status=prev_order_status,
        to_status=order.status,
        note=" ".join(note_parts)[:300],
        changed_by=admin_user,
    )

    record_admin_action(
        request,
        actor_override=admin_user,
        action=AdminActivityLog.Action.REFUND,
        target_module="ORDERS",
        target_id=order.order_number,
        summary=f"Processed {target_krw} {payment.currency} refund on {order.order_number} via {payment.provider}.",
        changes_diff={
            "refund_amount": str(target_krw),
            "payment_status": order.payment_status,
            "order_status": [prev_order_status, order.status],
            "restocked": did_restock,
            "provider_reference": refund_res.refund_reference,
        },
    )

    return order, payment
