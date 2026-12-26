"""Customer product reviews, review images, moderation, and helpful votes."""
from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedUUIDModel


class Review(TimeStampedUUIDModel):
    """Customer 1-5 star review with verified-purchase eligibility and admin moderation."""

    class ModerationStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Approval"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    product = models.ForeignKey(
        "catalog.Product",
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    order_item = models.OneToOneField(
        "orders.OrderItem",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="review",
    )
    rating = models.PositiveSmallIntegerField()
    title = models.CharField(max_length=160)
    comment = models.TextField()
    skin_type_context = models.CharField(max_length=40, blank=True)

    is_verified_purchase = models.BooleanField(default=False, db_index=True)
    moderation_status = models.CharField(
        max_length=16,
        choices=ModerationStatus.choices,
        default=ModerationStatus.PENDING,
        db_index=True,
    )
    admin_moderation_note = models.CharField(max_length=300, blank=True)
    helpful_count = models.PositiveIntegerField(default=0)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="moderated_reviews",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "reviews_review"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="uniq_user_product_review",
            ),
            models.CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="chk_review_rating_1_to_5",
            ),
        ]
        indexes = [
            models.Index(
                fields=["product", "moderation_status", "-created_at"],
                name="idx_rev_prod_mod_date",
            ),
        ]


class ReviewImage(TimeStampedUUIDModel):
    """Photo uploaded alongside a customer review."""

    review = models.ForeignKey(
        Review,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image_url = models.URLField(max_length=500)
    public_id = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "reviews_review_image"
        ordering = ["display_order", "created_at"]


class ReviewHelpfulVote(TimeStampedUUIDModel):
    """Single helpful vote per authenticated customer per review."""

    review = models.ForeignKey(
        Review,
        on_delete=models.CASCADE,
        related_name="helpful_votes",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="review_helpful_votes",
    )

    class Meta:
        db_table = "reviews_helpful_vote"
        constraints = [
            models.UniqueConstraint(
                fields=["review", "user"],
                name="uniq_review_user_helpful_vote",
            ),
        ]
