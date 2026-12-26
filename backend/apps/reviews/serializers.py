"""Public review serializers for Homepage and Product pages."""
from rest_framework import serializers

from .models import Review, ReviewImage


class ReviewImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewImage
        fields = ["id", "image_url", "display_order"]


class PublicReviewCardSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)
    brand_name = serializers.CharField(source="product.brand.name", read_only=True)
    images = ReviewImageSerializer(many=True, read_only=True)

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
