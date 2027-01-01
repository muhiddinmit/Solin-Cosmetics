"""
Official Google OAuth 2.0 and Kakao OAuth 2.0 Authorization Code integrations.
- Cryptographic single-use `state` nonces stored in Django cache / Redis (10-min TTL).
- Server-to-server authorization code exchange against official Google & Kakao endpoints.
- Secure account linking via `SocialAccount` requiring verified provider emails to
  prevent pre-hijack account takeover.
"""
from __future__ import annotations

import secrets
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import APIException, AuthenticationFailed, ValidationError

from ..models import SocialAccount, User
from .auth_service import establish_authenticated_session

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"

KAKAO_AUTH_ENDPOINT = "https://kauth.kakao.com/oauth/authorize"
KAKAO_TOKEN_ENDPOINT = "https://kauth.kakao.com/oauth/token"
KAKAO_USERINFO_ENDPOINT = "https://kapi.kakao.com/v2/user/me"

OAUTH_STATE_TTL_SECONDS = 600
HTTP_TIMEOUT_SECONDS = 12


class OAuthNotConfiguredError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "This social sign-in provider is not yet configured on the server."
    default_code = "oauth_not_configured"


def get_oauth_providers_status() -> dict:
    return {
        "google": {
            "configured": bool(
                settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET
            ),
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
        },
        "kakao": {
            "configured": bool(settings.KAKAO_OAUTH_CLIENT_ID),
            "redirect_uri": settings.KAKAO_OAUTH_REDIRECT_URI,
        },
    }


def _issue_oauth_state(provider: str, next_path: str = "/account.html") -> str:
    state = f"{provider.lower()}_{secrets.token_urlsafe(32)}"
    safe_next = next_path if (next_path and next_path.startswith("/")) else "/account.html"
    cache.set(
        f"oauth_state:{provider}:{state}",
        {"next": safe_next},
        timeout=OAUTH_STATE_TTL_SECONDS,
    )
    return state


def _consume_oauth_state(provider: str, state: str) -> dict:
    if not state:
        raise ValidationError({"state": "Missing OAuth security state parameter."})
    key = f"oauth_state:{provider}:{state}"
    stored = cache.get(key)
    cache.delete(key)
    if not stored:
        raise ValidationError(
            {"state": "Invalid or expired OAuth session state. Please try signing in again."}
        )
    return stored


def build_google_authorization_url(next_path: str = "/account.html") -> dict:
    if not (settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET):
        raise OAuthNotConfiguredError(
            "Google OAuth 2.0 is not configured. Add GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET to `.env`."
        )
    state = _issue_oauth_state(SocialAccount.Provider.GOOGLE, next_path)
    params = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "online",
        "prompt": "select_account",
        "state": state,
    }
    return {
        "provider": "google",
        "authorization_url": f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}",
        "state": state,
    }


def build_kakao_authorization_url(next_path: str = "/account.html") -> dict:
    if not settings.KAKAO_OAUTH_CLIENT_ID:
        raise OAuthNotConfiguredError(
            "Kakao OAuth 2.0 is not configured. Add KAKAO_OAUTH_CLIENT_ID to `.env`."
        )
    state = _issue_oauth_state(SocialAccount.Provider.KAKAO, next_path)
    params = {
        "client_id": settings.KAKAO_OAUTH_CLIENT_ID,
        "redirect_uri": settings.KAKAO_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "state": state,
    }
    return {
        "provider": "kakao",
        "authorization_url": f"{KAKAO_AUTH_ENDPOINT}?{urlencode(params)}",
        "state": state,
    }


def exchange_google_code(code: str) -> dict:
    token_res = requests.post(
        GOOGLE_TOKEN_ENDPOINT,
        data={
            "code": code,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    if token_res.status_code != 200:
        raise AuthenticationFailed("Failed to exchange Google authorization code.")

    access_token = token_res.json().get("access_token")
    if not access_token:
        raise AuthenticationFailed("Google did not return an access token.")

    profile_res = requests.get(
        GOOGLE_USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    if profile_res.status_code != 200:
        raise AuthenticationFailed("Failed to retrieve Google account profile.")

    info = profile_res.json()
    uid = str(info.get("sub") or "").strip()
    email = str(info.get("email") or "").strip().lower()
    email_verified = bool(info.get("email_verified"))

    if not uid or not email:
        raise AuthenticationFailed("Google account did not supply required identity or email.")
    if not email_verified:
        raise AuthenticationFailed("Google account email address must be verified.")

    return {
        "provider": SocialAccount.Provider.GOOGLE,
        "provider_uid": uid,
        "email": email,
        "email_verified": True,
        "first_name": str(info.get("given_name") or "")[:80],
        "last_name": str(info.get("family_name") or "")[:80],
        "avatar_url": str(info.get("picture") or "")[:500],
        "raw_metadata": {
            "name": info.get("name", ""),
            "locale": info.get("locale", ""),
        },
    }


def exchange_kakao_code(code: str) -> dict:
    payload = {
        "grant_type": "authorization_code",
        "client_id": settings.KAKAO_OAUTH_CLIENT_ID,
        "redirect_uri": settings.KAKAO_OAUTH_REDIRECT_URI,
        "code": code,
    }
    if settings.KAKAO_OAUTH_CLIENT_SECRET:
        payload["client_secret"] = settings.KAKAO_OAUTH_CLIENT_SECRET

    token_res = requests.post(
        KAKAO_TOKEN_ENDPOINT,
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded;charset=utf-8"},
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    if token_res.status_code != 200:
        raise AuthenticationFailed("Failed to exchange Kakao authorization code.")

    access_token = token_res.json().get("access_token")
    if not access_token:
        raise AuthenticationFailed("Kakao did not return an access token.")

    profile_res = requests.get(
        KAKAO_USERINFO_ENDPOINT,
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    if profile_res.status_code != 200:
        raise AuthenticationFailed("Failed to retrieve Kakao user profile.")

    info = profile_res.json()
    uid = str(info.get("id") or "").strip()
    kakao_account = info.get("kakao_account") or {}
    profile = kakao_account.get("profile") or {}
    email = str(kakao_account.get("email") or "").strip().lower()
    email_verified = bool(
        kakao_account.get("is_email_valid") and kakao_account.get("is_email_verified")
    )

    if not uid:
        raise AuthenticationFailed("Kakao response missing user identifier.")

    if email:
        if not email_verified:
            raise AuthenticationFailed(
                "A verified email address on your Kakao account is required to sign in."
            )
    else:
        # Personal Kakao apps without Biz-App conversion do not emit `account_email`;
        # assign a deterministic Kakao-UID-scoped address that cannot collide with real emails.
        email = f"kakao_{uid}@kakao.user.solincosmetics.com"
        email_verified = False

    nickname = str(profile.get("nickname") or "").strip()
    return {
        "provider": SocialAccount.Provider.KAKAO,
        "provider_uid": uid,
        "email": email,
        "email_verified": email_verified,
        "first_name": nickname[:80] or f"KakaoMember{uid[-4:]}",
        "last_name": "",
        "avatar_url": str(profile.get("profile_image_url") or "")[:500],
        "raw_metadata": {"nickname": nickname},
    }


@transaction.atomic
def link_or_authenticate_oauth_identity(request, identity: dict) -> User:
    provider = identity["provider"]
    provider_uid = identity["provider_uid"]
    email = identity["email"]

    existing_link = (
        SocialAccount.objects.select_related("user")
        .filter(provider=provider, provider_uid=provider_uid)
        .first()
    )
    if existing_link:
        user = existing_link.user
        if not user.is_active:
            raise AuthenticationFailed("This account has been deactivated.")
        establish_authenticated_session(request, user, remember_me=True)
        return user

    # Check if an account already exists with this verified email
    user = User.objects.filter(email__iexact=email).first()
    if user:
        if not user.is_active:
            raise AuthenticationFailed("This account has been deactivated.")
        if not identity.get("email_verified"):
            raise AuthenticationFailed(
                "Cannot link an unverified social email to an existing account."
            )
        if not user.is_email_verified:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified", "updated_at"])
    else:
        user = User.objects.create_user(
            email=email,
            password=None,
            first_name=identity.get("first_name", ""),
            last_name=identity.get("last_name", ""),
            role=User.Role.CUSTOMER,
            is_active=True,
            is_email_verified=bool(identity.get("email_verified", False)),
        )

    SocialAccount.objects.update_or_create(
        user=user,
        provider=provider,
        defaults={
            "provider_uid": provider_uid,
            "provider_email": email,
            "raw_metadata": identity.get("raw_metadata") or {},
        },
    )

    avatar_url = identity.get("avatar_url") or ""
    if avatar_url and not user.profile.avatar_url:
        user.profile.avatar_url = avatar_url
        user.profile.save(update_fields=["avatar_url", "updated_at"])

    establish_authenticated_session(request, user, remember_me=True)
    return user


def complete_google_oauth_callback(request, *, code: str, state: str) -> tuple[User, str]:
    if not (settings.GOOGLE_OAUTH_CLIENT_ID and settings.GOOGLE_OAUTH_CLIENT_SECRET):
        raise OAuthNotConfiguredError()
    state_meta = _consume_oauth_state(SocialAccount.Provider.GOOGLE, state)
    identity = exchange_google_code(code)
    user = link_or_authenticate_oauth_identity(request, identity)
    return user, state_meta.get("next", "/account.html")


def complete_kakao_oauth_callback(request, *, code: str, state: str) -> tuple[User, str]:
    if not settings.KAKAO_OAUTH_CLIENT_ID:
        raise OAuthNotConfiguredError()
    state_meta = _consume_oauth_state(SocialAccount.Provider.KAKAO, state)
    identity = exchange_kakao_code(code)
    user = link_or_authenticate_oauth_identity(request, identity)
    return user, state_meta.get("next", "/account.html")
