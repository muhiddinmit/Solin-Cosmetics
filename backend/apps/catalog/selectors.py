"""Catalog query optimization helpers."""
from django.db.models import Prefetch, QuerySet

from .models import Product, ProductVariant


def optimize_product_cards_queryset(qs: QuerySet[Product]) -> QuerySet[Product]:
    """Eliminates N+1 queries when serializing ProductCardSerializer lists."""
    active_variants_prefetch = Prefetch(
        "variants",
        queryset=ProductVariant.objects.filter(is_active=True)
        .select_related("inventory")
        .order_by("-is_default", "display_order", "created_at"),
        to_attr="active_variants",
    )
    return qs.select_related("brand", "category").prefetch_related(
        "images",
        active_variants_prefetch,
    )
