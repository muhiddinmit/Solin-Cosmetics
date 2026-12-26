"""Serializers for categories, brands, variants, product cards, and search suggestions."""
from __future__ import annotations

from rest_framework import serializers

from .models import Brand, Category, Product, ProductVariant, Wishlist


class BrandSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug", "origin_country", "logo_url"]


class SubcategorySerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "image_url",
            "display_order",
            "product_count",
        ]


class CategoryTreeSerializer(serializers.ModelSerializer):
    subcategories = serializers.SerializerMethodField()
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "image_url",
            "display_order",
            "is_featured",
            "product_count",
            "subcategories",
        ]

    def get_subcategories(self, obj: Category) -> list[dict]:
        prefetched = getattr(obj, "active_subcategories", None)
        if prefetched is None:
            prefetched = obj.subcategories.filter(is_active=True).order_by("display_order", "name")
        return SubcategorySerializer(prefetched, many=True).data


class ProductVariantSummarySerializer(serializers.ModelSerializer):
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    available_quantity = serializers.SerializerMethodField()
    is_in_stock = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "sku",
            "name",
            "variant_type",
            "color_hex",
            "price",
            "discount_price",
            "effective_price",
            "is_default",
            "available_quantity",
            "is_in_stock",
        ]

    def get_available_quantity(self, obj: ProductVariant) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.available_quantity if inv else 0

    def get_is_in_stock(self, obj: ProductVariant) -> bool:
        inv = getattr(obj, "inventory", None)
        return inv.is_in_stock if inv else False


class ProductCardSerializer(serializers.ModelSerializer):
    brand = BrandSummarySerializer(read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    category_slug = serializers.CharField(source="category.slug", read_only=True)
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    has_discount = serializers.BooleanField(read_only=True)
    discount_percentage = serializers.IntegerField(read_only=True)

    primary_image_url = serializers.SerializerMethodField()
    secondary_image_url = serializers.SerializerMethodField()
    default_variant_id = serializers.SerializerMethodField()
    default_variant_name = serializers.SerializerMethodField()
    in_stock = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "sku_prefix",
            "name",
            "slug",
            "short_description",
            "brand",
            "category_name",
            "category_slug",
            "base_price",
            "discount_price",
            "effective_price",
            "has_discount",
            "discount_percentage",
            "currency",
            "average_rating",
            "review_count",
            "total_sold",
            "is_featured",
            "is_trending",
            "suitable_skin_types",
            "suitable_hair_types",
            "routine_step",
            "primary_image_url",
            "secondary_image_url",
            "default_variant_id",
            "default_variant_name",
            "in_stock",
            "available_quantity",
        ]

    def _ordered_images(self, obj: Product) -> list:
        prefetched = getattr(obj, "_prefetched_objects_cache", {}).get("images")
        if prefetched is not None:
            return list(prefetched)
        return list(obj.images.all()[:2])

    def _active_variants(self, obj: Product) -> list[ProductVariant]:
        prefetched = getattr(obj, "active_variants", None)
        if prefetched is not None:
            return list(prefetched)
        cache = getattr(obj, "_prefetched_objects_cache", {}).get("variants")
        if cache is not None:
            return [v for v in cache if v.is_active]
        return list(obj.variants.filter(is_active=True).select_related("inventory"))

    def _default_variant(self, obj: Product) -> ProductVariant | None:
        variants = self._active_variants(obj)
        if not variants:
            return None
        for v in variants:
            if v.is_default:
                return v
        return variants[0]

    def get_primary_image_url(self, obj: Product) -> str:
        imgs = self._ordered_images(obj)
        return imgs[0].image_url if imgs else ""

    def get_secondary_image_url(self, obj: Product) -> str:
        imgs = self._ordered_images(obj)
        return imgs[1].image_url if len(imgs) > 1 else ""

    def get_default_variant_id(self, obj: Product) -> str | None:
        variant = self._default_variant(obj)
        return str(variant.id) if variant else None

    def get_default_variant_name(self, obj: Product) -> str:
        variant = self._default_variant(obj)
        return variant.name if variant else ""

    def get_in_stock(self, obj: Product) -> bool:
        for variant in self._active_variants(obj):
            inv = getattr(variant, "inventory", None)
            if inv and inv.is_in_stock:
                return True
        return False

    def get_available_quantity(self, obj: Product) -> int:
        total = 0
        for variant in self._active_variants(obj):
            inv = getattr(variant, "inventory", None)
            if inv:
                total += inv.available_quantity
        return total


class WishlistItemSerializer(serializers.ModelSerializer):
    product = ProductCardSerializer(read_only=True)

    class Meta:
        model = Wishlist
        fields = ["id", "product", "preferred_variant", "created_at"]
