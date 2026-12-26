"""Catalog category tree, live search suggestions, and wishlist endpoints."""
from __future__ import annotations

from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsActiveAuthenticated
from .models import Brand, Category, Product, ProductVariant, Wishlist
from .selectors import optimize_product_cards_queryset
from .serializers import (
    BrandSummarySerializer,
    CategoryTreeSerializer,
    ProductCardSerializer,
    WishlistItemSerializer,
)


class CategoryListView(APIView):
    """Hierarchical active category & subcategory tree."""

    permission_classes = [AllowAny]

    def get(self, request):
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
        categories = (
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
        return Response({"categories": CategoryTreeSerializer(categories, many=True).data})


class SearchSuggestionsView(APIView):
    """Live debounced search suggestions across product names, brands, and categories."""

    permission_classes = [AllowAny]

    def get(self, request):
        query = (request.query_params.get("q") or "").strip()
        if len(query) < 2:
            return Response({"query": query, "products": [], "brands": [], "categories": []})

        products_qs = (
            optimize_product_cards_queryset(Product.objects.filter(is_active=True))
            .filter(
                Q(name__icontains=query)
                | Q(brand__name__icontains=query)
                | Q(category__name__icontains=query)
                | Q(short_description__icontains=query)
                | Q(key_ingredients__name__icontains=query)
            )
            .distinct()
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
