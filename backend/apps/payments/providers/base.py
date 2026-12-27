"""Abstract contract and exceptions for modular payment providers."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from rest_framework import status
from rest_framework.exceptions import APIException


class PaymentGatewayNotConfiguredError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "This payment gateway is not yet configured with API credentials."
    default_code = "payment_gateway_not_configured"


class PaymentGatewayError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Payment authorization failed at the payment provider."
    default_code = "payment_gateway_error"


class WebhookSignatureError(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "Invalid payment webhook cryptographic signature."
    default_code = "invalid_webhook_signature"


@dataclass
class InitiationResult:
    provider: str
    provider_order_id: str
    provider_payment_key: str
    settlement_currency: str
    settlement_amount: Decimal
    client_config: dict[str, Any] = field(default_factory=dict)
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class ConfirmationResult:
    succeeded: bool
    provider_payment_key: str
    method_detail: str = ""
    receipt_url: str = ""
    failure_code: str = ""
    failure_message: str = ""
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class RefundResult:
    succeeded: bool
    refund_reference: str
    refunded_settlement_amount: Decimal
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedWebhookEvent:
    external_event_id: str
    event_type: str
    normalized_action: str  # "SUCCEEDED" | "FAILED" | "REFUNDED" | "IGNORED"
    order_number: str = ""
    provider_order_id: str = ""
    provider_payment_key: str = ""
    method_detail: str = ""
    failure_code: str = ""
    failure_message: str = ""
    sanitized_payload: dict[str, Any] = field(default_factory=dict)


class BasePaymentProvider(ABC):
    provider_code: str

    @abstractmethod
    def is_configured(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def initiate_payment(self, order, *, payment_method_type: str, return_base_url: str) -> InitiationResult:
        raise NotImplementedError

    @abstractmethod
    def confirm_payment(self, payment, *, confirmation_data: dict[str, Any]) -> ConfirmationResult:
        raise NotImplementedError

    @abstractmethod
    def refund_payment(self, payment, *, refund_settlement_amount: Decimal, reason: str = "") -> RefundResult:
        raise NotImplementedError

    @abstractmethod
    def verify_and_parse_webhook(self, *, raw_body: bytes, headers: dict[str, str]) -> ParsedWebhookEvent:
        raise NotImplementedError
