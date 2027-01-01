"""
Production Security Headers & Sensitive Endpoint Cache-Control Middleware.
- Prevents browser/proxy caching of authenticated customer, admin, payment, and order payloads.
- Enforces Permissions-Policy and Cross-Origin-Opener-Policy headers across responses.
"""
from __future__ import annotations

SENSITIVE_API_PREFIXES = (
    "/api/v1/auth/",
    "/api/v1/admin/",
    "/api/v1/customer/",
    "/api/v1/checkout/",
    "/api/v1/orders/",
    "/api/v1/payments/",
)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        response.setdefault(
            "Permissions-Policy",
            'camera=(), microphone=(), geolocation=(), payment=(self "https://js.stripe.com" "https://www.paypal.com")',
        )
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin-allow-popups")

        path = request.path or ""
        if path.startswith(SENSITIVE_API_PREFIXES):
            response["Cache-Control"] = "no-store, no-cache, must-revalidate, private"
            response["Pragma"] = "no-cache"

        return response
