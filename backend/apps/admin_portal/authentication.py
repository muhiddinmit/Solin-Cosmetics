"""
Dedicated DRF Authentication backend for the standalone Custom Admin Dashboard.
Strictly isolates administrator sessions (`Authorization: Bearer <admin_token>`)
from customer storefront cookie sessions.
"""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone
from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from .models import AdminSession

ADMIN_SESSION_HOURS = 12


def hash_admin_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_admin_session(user, request=None) -> tuple[AdminSession, str]:
    raw_token = f"sln_adm_{secrets.token_urlsafe(38)}"
    ip = None
    ua = ""
    if request is not None:
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
        ua = (request.META.get("HTTP_USER_AGENT") or "")[:255]

    session = AdminSession.objects.create(
        user=user,
        token_hash=hash_admin_token(raw_token),
        expires_at=timezone.now() + timedelta(hours=ADMIN_SESSION_HOURS),
        ip_address=ip,
        user_agent=ua,
    )
    return session, raw_token


class AdminTokenAuthentication(BaseAuthentication):
    """
    Authenticates requests bearing `Authorization: Bearer sln_adm_...`.
    Immediately rejects expired, revoked, deactivated, or downgraded accounts.
    """

    keyword = "Bearer"

    def authenticate_header(self, request):
        return self.keyword

    def authenticate(self, request):
        auth = get_authorization_header(request).split()
        if not auth or auth[0].lower() != self.keyword.lower().encode():
            return None

        if len(auth) != 2:
            raise AuthenticationFailed("Malformed administrator authorization header.")

        try:
            raw_token = auth[1].decode("utf-8").strip()
        except UnicodeError as exc:
            raise AuthenticationFailed("Invalid token encoding.") from exc

        token_hash = hash_admin_token(raw_token)
        admin_session = (
            AdminSession.objects.select_related("user")
            .filter(token_hash=token_hash)
            .first()
        )
        if not admin_session or not admin_session.is_valid:
            raise AuthenticationFailed("Administrator session is invalid or has expired.")

        request.admin_session = admin_session
        return (admin_session.user, admin_session)
