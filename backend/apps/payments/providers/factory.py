"""Factory resolving payment method / provider names to concrete provider adapters."""
from __future__ import annotations

from rest_framework.exceptions import ValidationError

from ..models import Payment
from .base import BasePaymentProvider
from .paypal import PayPalPaymentProvider
from .stripe_provider import StripePaymentProvider
from .toss import TossPaymentsProvider

_PROVIDERS: dict[str, BasePaymentProvider] = {
    Payment.Provider.STRIPE: StripePaymentProvider(),
    Payment.Provider.PAYPAL: PayPalPaymentProvider(),
    Payment.Provider.TOSS: TossPaymentsProvider(),
}

METHOD_TO_PROVIDER_AND_TYPE: dict[str, tuple[str, str]] = {
    "CARD": (Payment.Provider.STRIPE, Payment.MethodType.CARD),
    "GOOGLE_PAY": (Payment.Provider.STRIPE, Payment.MethodType.GOOGLE_PAY),
    "STRIPE": (Payment.Provider.STRIPE, Payment.MethodType.CARD),
    "PAYPAL": (Payment.Provider.PAYPAL, Payment.MethodType.PAYPAL_WALLET),
    "PAYPAL_WALLET": (Payment.Provider.PAYPAL, Payment.MethodType.PAYPAL_WALLET),
    "TOSS": (Payment.Provider.TOSS, Payment.MethodType.TOSS_PAY),
    "TOSS_PAY": (Payment.Provider.TOSS, Payment.MethodType.TOSS_PAY),
}


def get_payment_provider(provider_code: str) -> BasePaymentProvider:
    norm = (provider_code or "").strip().upper()
    provider = _PROVIDERS.get(norm)
    if not provider:
        raise ValidationError({"provider": f"Unsupported payment provider '{provider_code}'."})
    return provider


def resolve_method_to_provider(method_or_provider: str) -> tuple[BasePaymentProvider, str]:
    norm = (method_or_provider or "").strip().upper()
    entry = METHOD_TO_PROVIDER_AND_TYPE.get(norm)
    if not entry:
        raise ValidationError(
            {"payment_method": f"Unsupported payment method '{method_or_provider}'."}
        )
    provider_code, method_type = entry
    return get_payment_provider(provider_code), method_type


def get_gateways_public_availability() -> dict:
    stripe_ok = _PROVIDERS[Payment.Provider.STRIPE].is_configured()
    paypal_ok = _PROVIDERS[Payment.Provider.PAYPAL].is_configured()
    toss_ok = _PROVIDERS[Payment.Provider.TOSS].is_configured()
    return {
        "CARD": {"provider": "STRIPE", "configured": stripe_ok},
        "GOOGLE_PAY": {"provider": "STRIPE", "configured": stripe_ok},
        "PAYPAL": {"provider": "PAYPAL", "configured": paypal_ok},
        "TOSS": {"provider": "TOSS", "configured": toss_ok},
    }
