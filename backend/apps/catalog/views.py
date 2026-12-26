"""Catalog, dynamic filter metadata, paginated product search, details, and wishlist views."""
from __future__ import annotations

from decimal import Decimal
from django.db.models import Count, F, Max, Min, Prefetch, Q
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserProfile
from apps.common.pagination import StandardResultsSetPagination
from apps.common.permissions import IsActiveAuthenticated
from apps.reviews.models import Review
from apps.reviews.serializers import PublicReviewCardSerializer
from .filters import apply_catalog_filters_search_and_sort
from .models import (
    Brand,
    Category,
    Ingredient,
    Product,
    ProductBenefit,
    ProductIngredient,
    ProductVariant,
    RecentlyViewedProduct,
    Wishlist,
)
from .selectors import optimize_product_cards_queryset
from .serializers import (
    BrandSummarySerializer,
    CategoryTreeSerializer,
    IngredientFilterOptionSerializer,
    ProductBenefitSerializer,
    ProductCardSerializer,
    ProductDetailSerializer,
    WishlistItemSerializer,
)


def _category_tree_queryset():
    sub_qs = (
        Category.objects.filter(is_active=True)
        .annotate(
            product_count=Count(
                "products",
                filter=Q(products__is_active=True),
                distinct=True,
            )
        )
        .order_by("display_order", "name")
    )
    return (
        Category.objects.filter(parent__isnull=True, is_active=True)
        .annotate(
            product_count=Count(
                "products",
                filter=Q(products__is_active=True),
                distinct=True,
            )
            + Count(
                "subcategories__products",
                filter=Q(subcategories__products__is_active=True),
                distinct=True,
            )
        )
        .prefetch_related(
            Prefetch("subcategories", queryset=sub_qs, to_attr="active_subcategories")
        )
        .order_by("display_order", "name")
    )


class CategoryListView(APIView):
    """Hierarchical active category & subcategory tree."""

    permission_classes = [AllowAny]

    def get(self, request):
        categories = _category_tree_queryset()
        return Response({"categories": CategoryTreeSerializer(categories, many=True).data})


class CatalogFiltersMetadataView(APIView):
    """
    Returns dynamic database facets for all 10 catalog filters:
    categories, subcategories, brands, price bounds, skin types, hair types,
    ingredients, and product benefits.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        categories = _category_tree_queryset()
        brands = (
            Brand.objects.filter(is_active=True)
            .annotate(
                product_count=Count(
                    "products",
                    filter=Q(products__is_active=True),
                    distinct=True,
                )
            )
            .order_by("name")
        )
        ingredients = (
            Ingredient.objects.filter(is_featured_filter=True)
            .annotate(
                product_count=Count(
                    "products",
                    filter=Q(products__is_active=True),
                    distinct=True,
                )
            )
            .order_by("name")
        )
        benefits = (
            ProductBenefit.objects.annotate(
                product_count=Count(
                    "products",
                    filter=Q(products__is_active=True),
                    distinct=True,
                )
            )
            .order_by("name")
        )

        price_agg = (
            Product.objects.filter(is_active=True)
            .annotate(eff=Coalesce("discount_price", "base_price"))
            .aggregate(min_price=Min("eff"), max_price=Max("eff"))
        )

        return Response(
            {
                "categories": CategoryTreeSerializer(categories, many=True).data,
                "brands": [
                    {
                        **BrandSummarySerializer(b).data,
                        "product_count": b.product_count,
                    }
                    for b in brands
                ],
                "ingredients": IngredientFilterOptionSerializer(ingredients, many=True).data,
                "benefits": [
                    {
                        **ProductBenefitSerializer(bf).data,
                        "product_count": bf.product_count,
                    }
                    for bf in benefits
                ],
                "skin_types": [
                    {"code": code, "label": label}
                    for code, label in UserProfile.SkinType.choices
                ],
                "hair_types": [
                    {"code": code, "label": label}
                    for code, label in UserProfile.HairType.choices
                ],
                "price_bounds": {
                    "min": str(price_agg["min_price"] or Decimal("0.00")),
                    "max": str(price_agg["max_price"] or Decimal("200000.00")),
                },
                "sort_options": [
                    {"code": "best_selling", "label": "Best Selling"},
                    {"code": "newest", "label": "Newest Arrivals"},
                    {"code": "most_popular", "label": "Most Popular"},
                    {"code": "highest_rated", "label": "Highest Rated"},
                    {"code": "price_asc", "label": "Price: Low to High"},
                    {"code": "price_desc", "label": "Price: High to Low"},
                ],
            }
        )


class ProductCatalogListView(ListAPIView):
    """
    Paginated catalog product endpoint executing real PostgreSQL queries
    for all 10 filters, live search `q`, and all 6 sort modes.
    """

    permission_classes = [AllowAny]
    serializer_class = ProductCardSerializer
    pagination_class = StandardResultsSetPagination
    filter_backends = []  # Controlled directly by apply_catalog_filters_search_and_sort

    def get_queryset(self):
        base_qs = optimize_product_cards_queryset(Product.objects.filter(is_active=True))
        return apply_catalog_filters_search_and_sort(base_qs, self.request.query_params)


class ProductDetailView(APIView):
    """
    Individual Product Details endpoint returning gallery images, variations & live stock,
    key & full INCI ingredients, benefits, usage instructions, skin/hair compatibility,
    approved customer reviews with rating distribution, and related products.
    Also records view count and authenticated `RecentlyViewedProduct`.
    """

    permission_classes = [AllowAny]

    def get(self, request, slug: str):
        active_variants_prefetch = Prefetch(
            "variants",
            queryset=ProductVariant.objects.filter(is_active=True)
            .select_related("inventory")
            .order_by("-is_default", "display_order", "created_at"),
            to_attr="active_variants",
        )
        ingredients_prefetch = Prefetch(
            "product_ingredients",
            queryset=ProductIngredient.objects.select_related("ingredient").order_by(
                "display_order", "created_at"
            ),
        )

        product = get_object_or_404(
            Product.objects.select_related("brand", "category", "category__parent").prefetch_related(
                "images",
                "benefits",
                active_variants_prefetch,
                ingredients_prefetch,
            ),
            slug=slug,
            is_active=True,
        )

        # Increment view counter atomically
        Product.objects.filter(pk=product.pk).update(view_count=F("view_count") + 1)
        product.view_count += 1

        # Track RecentlyViewedProduct for authenticated shoppers
        is_wishlisted = False
        user_voted_review_ids: set[str] = set()
        if request.user and request.user.is_authenticated:
            RecentlyViewedProduct.objects.update_or_create(
                user=request.user,
                product=product,
            )
            is_wishlisted = Wishlist.objects.filter(
                user=request.user, product=product
            ).exists()
            user_voted_review_ids = {
                str(rid)
                for rid in request.user.review_helpful_votes.filter(
                    review__product=product
                ).values_list("review_id", flat=True)
            }

        # Approved customer reviews & 1-5 star breakdown
        approved_reviews_qs = (
            Review.objects.filter(
                product=product,
                moderation_status=Review.ModerationStatus.APPROVED,
            )
            .select_related("user", "product", "product__brand")
            .prefetch_related("images")
            .order_by("-is_verified_purchase", "-helpful_count", "-created_at")
        )
        rating_counts = {str(star): 0 for star in range(1, 6)}
        for row in approved_reviews_qs.values("rating").annotate(cnt=Count("id")):
            rating_counts[str(row["rating"])] = row["cnt"]

        reviews_payload = PublicReviewCardSerializer(
            approved_reviews_qs[:20], many=True
        ).data
        for rev_item in reviews_payload:
            rev_item["viewer_voted_helpful"] = str(rev_item["id"]) in user_voted_review_ids

        # Related products (same category or sibling subcategories under same parent)
        parent_id = product.category.parent_id or product.category_id
        related_qs = (
            optimize_product_cards_queryset(Product.objects.filter(is_active=True))
            .exclude(pk=product.pk)
            .filter(Q(category_id=product.category_id) | Q(category__parent_id=parent_id))
            .order_by("-is_featured", "-average_rating", "-total_sold")[:4]
        )
        related_list = list(related_qs)
        if len(related_list) < 4:
            fallback_qs = (
                optimize_product_cards_queryset(Product.objects.filter(is_active=True))
                .exclude(pk__in=[product.pk, *[p.pk for p in related_list]])
                .order_by("-total_sold", "-average_rating")[: 4 - len(related_list)]
            )
            related_list.extend(list(fallback_qs))

        return Response(
            {
                "product": ProductDetailSerializer(product).data,
                "is_wishlisted": is_wishlisted,
                "reviews_summary": {
                    "average_rating": str(product.average_rating),
                    "total_count": sum(rating_counts.values()),
                    "distribution": rating_counts,
                },
                "reviews": reviews_payload,
                "related_products": ProductCardSerializer(related_list, many=True).data,
            }
        )


class SearchSuggestionsView(APIView):
    """Live debounced search suggestions across product names, brands, and categories."""

    permission_classes = [AllowAny]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            return Response({"query": query, "products": [], "brands": [], "categories": []})

        ing_subq = ProductIngredient.objects.filter(
            product_id=product_outer_ref(),
            ingredient__name__icontains=query,
        )
        from django.db.models import Exists

        products_qs = (
            optimize_product_cards_queryset(Product.objects.filter(is_active=True))
            .filter(
                Q(name__icontains=query)
                | Q(brand__name__icontains=query)
                | Q(category__name__icontains=query)
                | Q(short_description__icontains=query)
                | Exists(ing_subq)
            )
            .order_by("-total_sold", "-average_rating")[:6]
        )

        brands_qs = Brand.objects.filter(is_active=True, name__icontains=query).order_by("name")[:4]
        categories_qs = Category.objects.filter(
            is_active=True, name__icontains=query
        ).order_by("display_order", "name")[:4]

        return Response(
            {
                "query": query,
                "products": ProductCardSerializer(products_qs, many=True).data,
                "brands": BrandSummarySerializer(brands_qs, many=True).data,
                "categories": [
                    {"id": str(c.id), "name": c.name, "slug": c.slug} for c in categories_qs
                ],
            }
        )


def product_outer_ref():
    from django.db.models import OuterRef

    return OuterRef("pk")


class CustomerWishlistView(APIView):
    """List customer wishlist or toggle/add a product in the wishlist."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        items = (
            Wishlist.objects.filter(user=request.user, product__is_active=True)
            .select_related("product", "product__brand", "product__category", "preferred_variant")
            .prefetch_related("product__images", "product__variants__inventory")
        )
        return Response(
            {
                "count": items.count(),
                "items": WishlistItemSerializer(items, many=True).data,
            }
        )

    def post(self, request):
        product_id = request.data.get("product_id")
        toggle = bool(request.data.get("toggle", True))
        variant_id = request.data.get("variant_id")

        product = get_object_or_404(Product, pk=product_id, is_active=True)
        preferred_variant = None
        if variant_id:
            preferred_variant = ProductVariant.objects.filter(
                pk=variant_id, product=product, is_active=True
            ).first()

        existing = Wishlist.objects.filter(user=request.user, product=product).first()
        if existing:
            if toggle:
                existing.delete()
                wishlisted = False
            else:
                if preferred_variant:
                    existing.preferred_variant = preferred_variant
                    existing.save(update_fields=["preferred_variant", "updated_at"])
                wishlisted = True
        else:
            Wishlist.objects.create(
                user=request.user,
                product=product,
                preferred_variant=preferred_variant,
            )
            wishlisted = True

        wishlist_ids = [
            str(pid)
            for pid in Wishlist.objects.filter(user=request.user).values_list(
                "product_id", flat=True
            )
        ]
        return Response(
            {
                "success": True,
                "wishlisted": wishlisted,
                "product_id": str(product.id),
                "count": len(wishlist_ids),
                "wishlist_product_ids": wishlist_ids,
            },
            status=status.HTTP_200_OK,
        )


class CustomerWishlistRemoveView(APIView):
    """Explicitly removes a product from the authenticated customer's wishlist."""

    permission_classes = [IsActiveAuthenticated]

    def delete(self, request, product_id):
        Wishlist.objects.filter(user=request.user, product_id=product_id).delete()
        count = Wishlist.objects.filter(user=request.user).count()
        return Response({"success": True, "wishlisted": False, "count": count})
