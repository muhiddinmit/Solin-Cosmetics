"""Administrative audit logging and review rating recalculation helpers."""
from __future__ import annotations

from decimal import Decimal
from django.db.models import Avg, Count

from apps.catalog.models import Product
from apps.reviews.models import Review
from ..models import AdminActivityLog


def record_admin_action(
    request,
    *,
    action: str,
    target_module: str,
    summary: str,
    target_id: str = "",
    changes_diff: dict | None = None,
    actor_override=None,
) -> AdminActivityLog:
    actor = actor_override or request.user
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
    ua = (request.META.get("HTTP_USER_AGENT") or "")[:255]

    return AdminActivityLog.objects.create(
        actor=actor,
        actor_role_snapshot=getattr(actor, "role", "UNKNOWN"),
        action=action,
        target_module=target_module,
        target_id=str(target_id or ""),
        summary=summary[:300],
        changes_diff=changes_diff or {},
        ip_address=ip,
        user_agent=ua,
    )


def recalculate_product_rating(product: Product) -> None:
    """Recomputes authoritative average_rating & review_count from APPROVED reviews."""
    agg = Review.objects.filter(
        product=product,
        moderation_status=Review.ModerationStatus.APPROVED,
    ).aggregate(avg_rating=Avg("rating"), count=Count("id"))

    count = int(agg["count"] or 0)
    avg = Decimal(str(agg["avg_rating"] or 0)).quantize(Decimal("0.01")) if count else Decimal("0.00")
    product.average_rating = avg
    product.review_count = count
    product.save(update_fields=["average_rating", "review_count", "updated_at"])
