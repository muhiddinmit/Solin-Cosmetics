"""Core authentication, session management, email verification, and password reset services."""
from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.tokens import default_token_generator
from django.contrib.sessions.models import Session
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework.exceptions import AuthenticationFailed, ValidationError

from apps.cart.services import merge_guest_cart_into_user
from ..models import EmailVerificationToken, User
from ..tasks import send_password_reset_email_task, send_verification_email_task

GUEST_CART_HEADER = "HTTP_X_GUEST_CART_TOKEN"
GUEST_CART_COOKIE = "solin_guest_cart"


def get_client_ip(request) -> str | None:
    forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def extract_guest_cart_token(request) -> str | None:
    return request.META.get(GUEST_CART_HEADER) or request.COOKIES.get(GUEST_CART_COOKIE)


def hash_verification_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def issue_email_verification_token(user: User) -> str:
    """Creates a hashed single-use 24-hour verification token and queues the email."""
    now = timezone.now()
    EmailVerificationToken.objects.filter(
        user=user,
        used_at__isnull=True,
    ).update(expires_at=now)

    raw_token = secrets.token_urlsafe(36)
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=hash_verification_token(raw_token),
        expires_at=now + timedelta(hours=24),
    )
    send_verification_email_task.delay(str(user.id), raw_token)
    return raw_token


def establish_authenticated_session(
    request,
    user: User,
    *,
    remember_me: bool = False,
) -> None:
    """Logs user into Django session, applies Remember-Me expiry, and merges guest cart."""
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    if remember_me:
        request.session.set_expiry(settings.SESSION_COOKIE_AGE)
    else:
        request.session.set_expiry(0)

    ip = get_client_ip(request)
    user.last_login_ip = ip
    user.save(update_fields=["last_login_ip", "last_login", "updated_at"])

    guest_token = extract_guest_cart_token(request)
    if guest_token:
        merge_guest_cart_into_user(user, guest_token)


@transaction.atomic
def register_customer(
    request,
    *,
    email: str,
    password: str,
    first_name: str,
    last_name: str = "",
    phone_number: str = "",
    marketing_opt_in: bool = False,
    remember_me: bool = True,
) -> User:
    user = User.objects.create_user(
        email=email,
        password=password,
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        phone_number=phone_number.strip(),
        role=User.Role.CUSTOMER,
        is_active=True,
        is_email_verified=False,
    )
    profile = user.profile
    if marketing_opt_in:
        profile.marketing_opt_in = True
        profile.save(update_fields=["marketing_opt_in", "updated_at"])

    issue_email_verification_token(user)
    establish_authenticated_session(request, user, remember_me=remember_me)
    return user


def authenticate_and_login(
    request,
    *,
    email: str,
    password: str,
    remember_me: bool = False,
) -> User:
    normalized_email = email.strip().lower()
    candidate = User.objects.filter(email__iexact=normalized_email).first()
    if candidate and not candidate.is_active and candidate.check_password(password):
        raise AuthenticationFailed("This account has been deactivated. Please contact support.")

    user = authenticate(request, username=normalized_email, password=password)
    if user is None:
        raise AuthenticationFailed("Invalid email or password.")

    establish_authenticated_session(request, user, remember_me=remember_me)
    return user


def terminate_session(request) -> None:
    logout(request)


@transaction.atomic
def verify_email_with_token(raw_token: str) -> User:
    token_hash = hash_verification_token(raw_token.strip())
    record = (
        EmailVerificationToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=token_hash)
        .first()
    )
    if not record or not record.is_valid:
        raise ValidationError({"token": "This verification link is invalid or has expired."})

    now = timezone.now()
    record.used_at = now
    record.save(update_fields=["used_at", "updated_at"])

    user = record.user
    if not user.is_email_verified:
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified", "updated_at"])
    return user


def initiate_password_reset(email: str) -> None:
    normalized_email = email.strip().lower()
    user = User.objects.filter(email__iexact=normalized_email, is_active=True).first()
    if not user:
        return  # Prevent account enumeration

    uid = urlsafe_base64_encode(force_bytes(str(user.pk)))
    token = default_token_generator.make_token(user)
    send_password_reset_email_task.delay(str(user.id), uid, token)


def _revoke_other_user_sessions(user: User, keep_session_key: str | None = None) -> None:
    active_sessions = Session.objects.filter(expire_date__gte=timezone.now())
    uid_str = str(user.pk)
    keys_to_delete = []
    for session in active_sessions.iterator():
        if keep_session_key and session.session_key == keep_session_key:
            continue
        decoded = session.get_decoded()
        if str(decoded.get("_auth_user_id")) == uid_str:
            keys_to_delete.append(session.session_key)
    if keys_to_delete:
        Session.objects.filter(session_key__in=keys_to_delete).delete()


@transaction.atomic
def confirm_password_reset(*, uid: str, token: str, new_password: str) -> User:
    try:
        user_id = force_str(urlsafe_base64_decode(uid))
        user = User.objects.get(pk=user_id, is_active=True)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist) as exc:
        raise ValidationError({"token": "Invalid or expired password reset link."}) from exc

    if not default_token_generator.check_token(user, token):
        raise ValidationError({"token": "Invalid or expired password reset link."})

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    _revoke_other_user_sessions(user)
    return user


@transaction.atomic
def change_authenticated_password(
    request,
    *,
    user: User,
    current_password: str,
    new_password: str,
) -> None:
    if not user.check_password(current_password):
        raise ValidationError({"current_password": "Your current password is incorrect."})
    if current_password == new_password:
        raise ValidationError(
            {"new_password": "Your new password must be different from your current password."}
        )

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])
    update_session_auth_hash(request, user)
    _revoke_other_user_sessions(user, keep_session_key=request.session.session_key)
