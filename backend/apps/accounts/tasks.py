"""Celery asynchronous tasks for account security emails."""
from __future__ import annotations

import logging
from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail

from .models import User

logger = logging.getLogger(__name__)


@shared_task(name="accounts.send_verification_email")
def send_verification_email_task(user_id: str, raw_token: str) -> bool:
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if not user:
        return False

    verify_url = f"{settings.FRONTEND_URL}/auth-callback.html?action=verify-email&token={raw_token}"
    subject = "Verify Your Solin Cosmetics Account"
    body = (
        f"Hello {user.full_name},\n\n"
        f"Welcome to Solin Cosmetics. Please verify your email address by visiting the secure link below:\n\n"
        f"{verify_url}\n\n"
        f"This link expires in 24 hours. If you did not create an account, you may safely ignore this message.\n\n"
        f"Warm regards,\nSolin Cosmetics Concierge"
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    logger.info("Dispatched email verification message to %s", user.email)
    return True


@shared_task(name="accounts.send_password_reset_email")
def send_password_reset_email_task(user_id: str, uid: str, token: str) -> bool:
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if not user:
        return False

    reset_url = (
        f"{settings.FRONTEND_URL}/auth-callback.html?action=reset-password"
        f"&uid={uid}&token={token}"
    )
    subject = "Reset Your Solin Cosmetics Password"
    body = (
        f"Hello {user.full_name},\n\n"
        f"We received a request to reset the password for your Solin Cosmetics account.\n"
        f"Use the secure link below to choose a new password:\n\n"
        f"{reset_url}\n\n"
        f"If you did not request a password reset, please ignore this email—your account remains secure.\n\n"
        f"Warm regards,\nSolin Cosmetics Security Team"
    )
    send_mail(
        subject=subject,
        message=body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[user.email],
        fail_silently=False,
    )
    logger.info("Dispatched password reset message to %s", user.email)
    return True
