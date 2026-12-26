"""Review helpful vote and public listing endpoints."""
from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsActiveAuthenticated
from .models import Review, ReviewHelpfulVote
from .serializers import PublicReviewCardSerializer


class PublicReviewListView(APIView):
    """Lists approved marketplace reviews with optional product/rating/verified filters."""

    permission_classes = [AllowAny]

    def get(self, request):
        qs = (
            Review.objects.filter(
                moderation_status=Review.ModerationStatus.APPROVED,
                product__is_active=True,
            )
            .select_related("user", "product", "product__brand")
            .prefetch_related("images")
            .order_by("-is_verified_purchase", "-helpful_count", "-created_at")
        )
        product_slug = (request.query_params.get("product") or "").strip()
        if product_slug:
            qs = qs.filter(product__slug=product_slug)

        rating = (request.query_params.get("rating") or "").strip()
        if rating.isdigit():
            qs = qs.filter(rating=int(rating))

        verified_only = (request.query_params.get("verified_only") or "").strip().lower()
        if verified_only in {"1", "true", "yes"}:
            qs = qs.filter(is_verified_purchase=True)

        items = list(qs[:36])
        return Response(
            {
                "count": len(items),
                "results": PublicReviewCardSerializer(items, many=True).data,
            }
        )


class ReviewHelpfulToggleView(APIView):
    """Toggles an authenticated shopper's helpful vote on an approved review."""

    permission_classes = [IsActiveAuthenticated]

    @transaction.atomic
    def post(self, request, review_id):
        review = get_object_or_404(
            Review.objects.select_for_update(),
            pk=review_id,
            moderation_status=Review.ModerationStatus.APPROVED,
        )
        existing = ReviewHelpfulVote.objects.filter(
            review=review, user=request.user
        ).first()
        if existing:
            existing.delete()
            voted = False
        else:
            ReviewHelpfulVote.objects.create(review=review, user=request.user)
            voted = True

        review.helpful_count = ReviewHelpfulVote.objects.filter(review=review).count()
        review.save(update_fields=["helpful_count", "updated_at"])
        return Response(
            {
                "success": True,
                "voted_helpful": voted,
                "helpful_count": review.helpful_count,
            }
        )
