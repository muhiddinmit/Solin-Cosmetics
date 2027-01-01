"""
Public Review listing, Verified-Purchase Review submission (with photo uploads
and moderation queue), and Helpful Vote endpoints.
"""
from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Product
from apps.common.permissions import IsActiveAuthenticated
from apps.common.storage import MediaStorageService
from apps.orders.models import Order, OrderItem
from .models import Review, ReviewHelpfulVote, ReviewImage
from .serializers import PublicReviewCardSerializer, ReviewCreateInputSerializer

ELIGIBLE_ORDER_STATUSES = [
    Order.Status.CONFIRMED,
    Order.Status.PROCESSING,
    Order.Status.SHIPPED,
    Order.Status.DELIVERED,
]


class PublicReviewListView(APIView):
    """
    - `GET /api/v1/reviews/`: Lists approved marketplace reviews with aggregate rating
      distribution, product/star/verified/photo filters, and sorting.
    - `POST /api/v1/reviews/`: Submits a verified-purchase customer review (1–5 stars,
      written review, up to 4 validated review images) into the PENDING moderation queue.
    """

    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsActiveAuthenticated()]
        return [AllowAny()]

    def get(self, request):
        base_qs = Review.objects.filter(
            moderation_status=Review.ModerationStatus.APPROVED,
            product__is_active=True,
        )

        product_slug = (request.query_params.get("product") or "").strip()
        if product_slug:
            base_qs = base_qs.filter(product__slug=product_slug)

        # Compute summary metrics across the product/global approved set before star filtering
        agg = base_qs.aggregate(
            total=Count("id"),
            avg_rating=Avg("rating"),
            verified_count=Count("id", filter=Q(is_verified_purchase=True)),
            r5=Count("id", filter=Q(rating=5)),
            r4=Count("id", filter=Q(rating=4)),
            r3=Count("id", filter=Q(rating=3)),
            r2=Count("id", filter=Q(rating=2)),
            r1=Count("id", filter=Q(rating=1)),
        )
        avg_dec = (
            Decimal(str(agg["avg_rating"] or 0)).quantize(Decimal("0.01"))
            if agg["total"]
            else Decimal("0.00")
        )

        qs = base_qs.select_related("user", "product", "product__brand").prefetch_related("images")

        rating = (request.query_params.get("rating") or "").strip()
        if rating.isdigit() and 1 <= int(rating) <= 5:
            qs = qs.filter(rating=int(rating))

        verified_only = (request.query_params.get("verified_only") or "").strip().lower()
        if verified_only in {"1", "true", "yes"}:
            qs = qs.filter(is_verified_purchase=True)

        with_photos = (request.query_params.get("with_photos") or "").strip().lower()
        if with_photos in {"1", "true", "yes"}:
            qs = qs.filter(images__isnull=False).distinct()

        sort = (request.query_params.get("sort") or "helpful").strip().lower()
        if sort == "newest":
            qs = qs.order_by("-created_at")
        elif sort == "highest":
            qs = qs.order_by("-rating", "-helpful_count", "-created_at")
        elif sort == "lowest":
            qs = qs.order_by("rating", "-created_at")
        else:
            qs = qs.order_by("-is_verified_purchase", "-helpful_count", "-created_at")

        items = list(qs[:48])
        viewer_voted_ids: set = set()
        if request.user and request.user.is_authenticated and items:
            viewer_voted_ids = set(
                ReviewHelpfulVote.objects.filter(
                    user=request.user,
                    review_id__in=[r.id for r in items],
                ).values_list("review_id", flat=True)
            )

        return Response(
            {
                "count": len(items),
                "summary": {
                    "total_approved": int(agg["total"] or 0),
                    "average_rating": str(avg_dec),
                    "verified_count": int(agg["verified_count"] or 0),
                    "distribution": {
                        "5": int(agg["r5"] or 0),
                        "4": int(agg["r4"] or 0),
                        "3": int(agg["r3"] or 0),
                        "2": int(agg["r2"] or 0),
                        "1": int(agg["r1"] or 0),
                    },
                },
                "results": PublicReviewCardSerializer(
                    items,
                    many=True,
                    context={"viewer_voted_ids": viewer_voted_ids},
                ).data,
            }
        )

    @transaction.atomic
    def post(self, request):
        serializer = ReviewCreateInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if data.get("product_id"):
            product = Product.objects.filter(pk=data["product_id"], is_active=True).first()
        else:
            product = Product.objects.filter(slug=data["product_slug"], is_active=True).first()

        if not product:
            raise ValidationError({"product": "Product not found."})

        if Review.objects.filter(user=request.user, product=product).exists():
            raise ValidationError(
                {"review": "You have already submitted a review for this product."}
            )

        eligible_order_item = (
            OrderItem.objects.filter(
                order__user=request.user,
                order__status__in=ELIGIBLE_ORDER_STATUSES,
                product=product,
                review__isnull=True,
            )
            .order_by("-created_at")
            .first()
        )
        if not eligible_order_item:
            raise PermissionDenied(
                "Only customers with a confirmed purchase of this formulation are eligible to submit a verified purchase review."
            )

        uploaded_files = request.FILES.getlist("images")
        if len(uploaded_files) > 4:
            raise ValidationError({"images": "You may upload at most 4 photos per review."})

        stored_assets: list[dict[str, str]] = []
        for f_obj in uploaded_files:
            stored_assets.append(MediaStorageService.upload_image(f_obj, folder="reviews"))

        skin_ctx = (data.get("skin_type_context") or "").strip()
        if not skin_ctx:
            profile = getattr(request.user, "profile", None)
            if profile and profile.skin_type:
                skin_ctx = f"{profile.skin_type.replace('_', ' ').title()} Skin"

        review = Review.objects.create(
            product=product,
            user=request.user,
            order_item=eligible_order_item,
            rating=data["rating"],
            title=data["title"],
            comment=data["comment"],
            skin_type_context=skin_ctx[:40],
            is_verified_purchase=True,
            moderation_status=Review.ModerationStatus.PENDING,
        )

        for idx, asset in enumerate(stored_assets):
            ReviewImage.objects.create(
                review=review,
                image_url=asset["url"],
                public_id=asset["public_id"],
                display_order=idx,
            )

        return Response(
            {
                "success": True,
                "message": "Thank you! Your verified purchase review has been submitted and awaits moderation approval.",
                "review": {
                    "id": str(review.id),
                    "product_slug": product.slug,
                    "product_name": product.name,
                    "rating": review.rating,
                    "title": review.title,
                    "is_verified_purchase": review.is_verified_purchase,
                    "moderation_status": review.moderation_status,
                    "image_count": len(stored_assets),
                },
            },
            status=status.HTTP_201_CREATED,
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
