"""Serializers for Public Review cards and Verified-Purchase Review submission."""
from __future__ import annotations

from rest_framework import serializers

from .models import Review, ReviewImage


class ReviewImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewImage
        fields = ["id", "image_url", "display_order"]


class ReviewCreateInputSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    product_slug = serializers.SlugField(max_length=250, required=False, allow_blank=True)
    rating = serializers.IntegerField(min_value=1, max_value=5)
    title = serializers.CharField(max_length=160, trim_whitespace=True)
    comment = serializers.CharField(min_length=10, max_length=3000, trim_whitespace=True)
    skin_type_context = serializers.CharField(
        max_length=40,
        required=False,
        allow_blank=True,
        default="",
    )

    def validate(self, attrs):
        if not attrs.get("product_id") and not attrs.get("product_slug"):
            raise serializers.ValidationError(
                {"product": "Either product_id or product_slug is required."}
            )
        return attrs


class PublicReviewCardSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)
    brand_name = serializers.CharField(source="product.brand.name", read_only=True)
    images = ReviewImageSerializer(many=True, read_only=True)
    viewer_voted_helpful = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = [
            "id",
            "product",
            "product_name",
            "product_slug",
            "brand_name",
            "author_name",
            "rating",
            "title",
            "comment",
            "skin_type_context",
            "is_verified_purchase",
            "helpful_count",
            "viewer_voted_helpful",
            "images",
            "created_at",
        ]

    def get_author_name(self, obj: Review) -> str:
        first = (obj.user.first_name or "").strip()
        last = (obj.user.last_name or "").strip()
        if first and last:
            return f"{first} {last[0]}."
        if first:
            return first
        email_prefix = obj.user.email.split("@")[0]
        return f"{email_prefix[:3]}***"

    def get_viewer_voted_helpful(self, obj: Review) -> bool:
        voted_ids: set = self.context.get("viewer_voted_ids") or set()
        return obj.id in voted_ids
