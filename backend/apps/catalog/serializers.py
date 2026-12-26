"""Serializers for categories, brands, variants, product cards, and search suggestions."""
from __future__ import annotations

from rest_framework import serializers

from .models import (
    Brand,
    Category,
    Ingredient,
    Product,
    ProductBenefit,
    ProductImage,
    ProductIngredient,
    ProductVariant,
    Wishlist,
)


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


class ProductImageDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "variant", "image_url", "alt_text", "is_primary", "display_order"]


class ProductKeyIngredientSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="ingredient.id", read_only=True)
    name = serializers.CharField(source="ingredient.name", read_only=True)
    slug = serializers.CharField(source="ingredient.slug", read_only=True)
    inci_name = serializers.CharField(source="ingredient.inci_name", read_only=True)
    function_summary = serializers.CharField(
        source="ingredient.function_summary", read_only=True
    )

    class Meta:
        model = ProductIngredient
        fields = [
            "id",
            "name",
            "slug",
            "inci_name",
            "function_summary",
            "concentration_note",
            "is_hero_ingredient",
        ]


class ProductBenefitSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductBenefit
        fields = ["id", "name", "slug", "description"]


class IngredientFilterOptionSerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Ingredient
        fields = ["id", "name", "slug", "inci_name", "function_summary", "product_count"]


class ProductDetailSerializer(serializers.ModelSerializer):
    brand = BrandSummarySerializer(read_only=True)
    category = serializers.SerializerMethodField()
    parent_category = serializers.SerializerMethodField()
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    has_discount = serializers.BooleanField(read_only=True)
    discount_percentage = serializers.IntegerField(read_only=True)
    routine_step_label = serializers.CharField(
        source="get_routine_step_display", read_only=True
    )

    images = ProductImageDetailSerializer(many=True, read_only=True)
    variants = serializers.SerializerMethodField()
    hero_ingredients = ProductKeyIngredientSerializer(
        source="product_ingredients", many=True, read_only=True
    )
    benefits = ProductBenefitSerializer(many=True, read_only=True)
    in_stock = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "sku_prefix",
            "name",
            "slug",
            "brand",
            "category",
            "parent_category",
            "short_description",
            "description",
            "full_ingredients_text",
            "hero_ingredients",
            "benefits",
            "usage_instructions",
            "suitable_skin_types",
            "suitable_hair_types",
            "routine_step",
            "routine_step_label",
            "base_price",
            "discount_price",
            "effective_price",
            "has_discount",
            "discount_percentage",
            "currency",
            "average_rating",
            "review_count",
            "total_sold",
            "view_count",
            "is_featured",
            "is_trending",
            "images",
            "variants",
            "in_stock",
            "available_quantity",
            "created_at",
        ]

    def get_category(self, obj: Product) -> dict:
        return {
            "id": str(obj.category.id),
            "name": obj.category.name,
            "slug": obj.category.slug,
        }

    def get_parent_category(self, obj: Product) -> dict | None:
        parent = obj.category.parent
        if not parent:
            return None
        return {
            "id": str(parent.id),
            "name": parent.name,
            "slug": parent.slug,
        }

    def get_variants(self, obj: Product) -> list[dict]:
        variants = getattr(obj, "active_variants", None)
        if variants is None:
            variants = (
                obj.variants.filter(is_active=True)
                .select_related("inventory")
                .order_by("-is_default", "display_order", "created_at")
            )
        return ProductVariantSummarySerializer(variants, many=True).data

    def get_in_stock(self, obj: Product) -> bool:
        variants = getattr(obj, "active_variants", None) or obj.variants.filter(
            is_active=True
        ).select_related("inventory")
        return any(
            getattr(v, "inventory", None) and v.inventory.is_in_stock for v in variants
        )

    def get_available_quantity(self, obj: Product) -> int:
        variants = getattr(obj, "active_variants", None) or obj.variants.filter(
            is_active=True
        ).select_related("inventory")
        return sum(
            v.inventory.available_quantity
            for v in variants
            if getattr(v, "inventory", None)
        )

