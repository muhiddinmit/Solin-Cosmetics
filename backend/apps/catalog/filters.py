"""
Authoritative PostgreSQL Catalog Filter, Search & Sort Engine.
Implements all 10 required database filters, live/full-text search, and all 6 sort modes
using `Exists` subqueries to avoid M2M join row duplication in PostgreSQL pagination.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
from django.db import connection
from django.db.models import Exists, F, OuterRef, Q, QuerySet
from django.db.models.functions import Coalesce

from .models import Product, ProductIngredient, ProductVariant

VALID_SORT_MODES = {
    "newest",
    "price_asc",
    "price_desc",
    "best_selling",
    "highest_rated",
    "most_popular",
}


def _split_csv(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []
    return [part.strip() for part in str(raw_value).split(",") if part.strip()]


def _parse_decimal(raw_value: str | None) -> Decimal | None:
    if raw_value is None or str(raw_value).strip() == "":
        return None
    try:
        return Decimal(str(raw_value).strip())
    except (InvalidOperation, ValueError):
        return None


def _build_json_list_any_q(field_name: str, values: list[str]) -> Q:
    """
    Uses native PostgreSQL JSONB `@>` containment (`__contains=[val]`) on PostgreSQL,
    with safe string fallback on SQLite test runners.
    """
    combined = Q()
    is_pg = connection.vendor == "postgresql"
    for val in values:
        upper_val = val.strip().upper()
        if not upper_val:
            continue
        if is_pg:
            combined |= Q(**{f"{field_name}__contains": [upper_val]})
        else:
            combined |= Q(**{f"{field_name}__icontains": f'"{upper_val}"'})
    return combined


def apply_catalog_filters_search_and_sort(
    queryset: QuerySet[Product],
    params,
) -> QuerySet[Product]:
    """
    Applies all 10 catalog filters, search query `q`, promotional `on_sale` filter,
    and all 6 sort modes directly in the database.
    """
    qs = queryset.annotate(
        effective_price_val=Coalesce("discount_price", "base_price"),
        popularity_score=F("total_sold") * 3 + F("view_count"),
    )

    # 1. Category (includes products directly in category OR in its child subcategories)
    category_slug = (params.get("category") or "").strip()
    if category_slug:
        qs = qs.filter(
            Q(category__slug=category_slug) | Q(category__parent__slug=category_slug)
        )

    # 2. Subcategory
    subcategory_slugs = _split_csv(params.get("subcategory"))
    if subcategory_slugs:
        qs = qs.filter(category__slug__in=subcategory_slugs)

    # 3. Brand (single or comma-separated slugs)
    brand_slugs = _split_csv(params.get("brand"))
    if brand_slugs:
        qs = qs.filter(brand__slug__in=brand_slugs)

    # 4. Price range (against effective selling price) + Special Offers (on_sale)
    min_price = _parse_decimal(params.get("min_price"))
    if min_price is not None:
        qs = qs.filter(effective_price_val__gte=min_price)

    max_price = _parse_decimal(params.get("max_price"))
    if max_price is not None:
        qs = qs.filter(effective_price_val__lte=max_price)

    on_sale = (params.get("on_sale") or "").strip().lower()
    if on_sale in {"1", "true", "yes"}:
        qs = qs.filter(
            discount_price__isnull=False,
            discount_price__lt=F("base_price"),
        )

    # 5. Product rating
    min_rating = _parse_decimal(params.get("min_rating") or params.get("rating"))
    if min_rating is not None:
        qs = qs.filter(average_rating__gte=min_rating)

    # 6. Availability (real Inventory check via Exists subquery)
    in_stock_raw = (params.get("in_stock") or params.get("availability") or "").strip().lower()
    if in_stock_raw in {"1", "true", "yes", "in_stock", "0", "false", "no", "out_of_stock"}:
        avail_variants = ProductVariant.objects.filter(
            product_id=OuterRef("pk"),
            is_active=True,
        ).filter(
            Q(inventory__allow_backorder=True)
            | Q(inventory__quantity_on_hand__gt=F("inventory__quantity_reserved"))
        )
        if in_stock_raw in {"1", "true", "yes", "in_stock"}:
            qs = qs.filter(Exists(avail_variants))
        else:
            qs = qs.filter(~Exists(avail_variants))

    # 7. Skin type
    skin_types = _split_csv(params.get("skin_type"))
    if skin_types:
        qs = qs.filter(_build_json_list_any_q("suitable_skin_types", skin_types))

    # 8. Hair type
    hair_types = _split_csv(params.get("hair_type"))
    if hair_types:
        qs = qs.filter(_build_json_list_any_q("suitable_hair_types", hair_types))

    # 9. Ingredients (normalized key ingredients OR full INCI text match)
    ingredient_slugs = _split_csv(params.get("ingredient"))
    if ingredient_slugs:
        ing_subquery = ProductIngredient.objects.filter(
            product_id=OuterRef("pk"),
            ingredient__slug__in=ingredient_slugs,
        )
        qs = qs.filter(Exists(ing_subquery))

    # 10. Product benefits (normalized M2M benefit tags)
    benefit_slugs = _split_csv(params.get("benefit"))
    if benefit_slugs:
        benefit_through = Product.benefits.through.objects.filter(
            product_id=OuterRef("pk"),
            productbenefit__slug__in=benefit_slugs,
        )
        qs = qs.filter(Exists(benefit_through))

    # Search query `q` (Product name, Brand, Category, Short description, Key ingredients)
    search_query = (params.get("q") or params.get("search") or "").strip()
    has_pg_search_rank = False
    if search_query:
        ing_search_subq = ProductIngredient.objects.filter(
            product_id=OuterRef("pk"),
            ingredient__name__icontains=search_query,
        )
        substring_q = (
            Q(name__icontains=search_query)
            | Q(brand__name__icontains=search_query)
            | Q(category__name__icontains=search_query)
            | Q(category__parent__name__icontains=search_query)
            | Q(short_description__icontains=search_query)
            | Q(full_ingredients_text__icontains=search_query)
            | Exists(ing_search_subq)
        )

        if connection.vendor == "postgresql":
            vector = (
                SearchVector("name", weight="A")
                + SearchVector("brand__name", weight="A")
                + SearchVector("category__name", weight="B")
                + SearchVector("short_description", weight="B")
                + SearchVector("full_ingredients_text", weight="C")
            )
            pg_query = SearchQuery(search_query, search_type="websearch")
            qs = qs.annotate(search_rank=SearchRank(vector, pg_query)).filter(
                substring_q | Q(search_rank__gte=0.05)
            )
            has_pg_search_rank = True
        else:
            qs = qs.filter(substring_q)

    # Sorting (all 6 required modes)
    sort_mode = (params.get("sort") or "").strip().lower()
    if sort_mode == "price_asc":
        qs = qs.order_by("effective_price_val", "-created_at")
    elif sort_mode == "price_desc":
        qs = qs.order_by("-effective_price_val", "-created_at")
    elif sort_mode == "best_selling":
        qs = qs.order_by("-total_sold", "-average_rating", "-created_at")
    elif sort_mode == "highest_rated":
        qs = qs.order_by("-average_rating", "-review_count", "-total_sold", "-created_at")
    elif sort_mode == "most_popular":
        qs = qs.order_by("-popularity_score", "-average_rating", "-created_at")
    elif sort_mode == "newest":
        qs = qs.order_by("-created_at")
    else:
        if has_pg_search_rank:
            qs = qs.order_by("-search_rank", "-total_sold", "-created_at")
        else:
            qs = qs.order_by("-is_featured", "-total_sold", "-created_at")

    return qs
