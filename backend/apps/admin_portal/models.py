"""Dedicated AdminSession authentication token and immutable AdminActivityLog models."""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.common.models import TimeStampedUUIDModel


class AdminSession(TimeStampedUUIDModel):
    """
    Dedicated server-revocable authentication session for the standalone
    `admin-dashboard/` application (isolated from customer storefront sessions).
    Stores only the SHA-256 hash of the bearer token.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="admin_sessions",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    expires_at = models.DateTimeField(db_index=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "admin_session"
        ordering = ["-created_at"]

    @property
    def is_valid(self) -> bool:
        return (
            self.revoked_at is None
            and self.expires_at > timezone.now()
            and self.user.is_active
            and self.user.is_admin_portal_user
        )


class AdminActivityLog(TimeStampedUUIDModel):
    """Records administrative actions across products, orders, CMS, AI, and users."""

    class Action(models.TextChoices):
        ADMIN_LOGIN = "ADMIN_LOGIN", "Admin Signed In"
        ADMIN_LOGOUT = "ADMIN_LOGOUT", "Admin Signed Out"
        CREATE = "CREATE", "Created"
        UPDATE = "UPDATE", "Updated"
        DELETE = "DELETE", "Deleted"
        STATUS_CHANGE = "STATUS_CHANGE", "Status Changed"
        REFUND = "REFUND", "Refund Processed"
        MODERATE = "MODERATE", "Review Moderated"
        CONFIG_CHANGE = "CONFIG_CHANGE", "Configuration Updated"

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="admin_activity_logs",
    )
    actor_role_snapshot = models.CharField(max_length=20)
    action = models.CharField(max_length=24, choices=Action.choices, db_index=True)
    target_module = models.CharField(max_length=40, db_index=True)
    target_id = models.CharField(max_length=80, blank=True)
    summary = models.CharField(max_length=300)
    changes_diff = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "admin_activity_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["target_module", "-created_at"],
                name="idx_adminlog_mod_date",
            ),
        ]
