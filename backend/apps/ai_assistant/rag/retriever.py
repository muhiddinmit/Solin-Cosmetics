"""
PostgreSQL Product & Complementary Routine Retriever for Solin Beauty Concierge.
Queries live `Product`, `ProductVariant`, `Inventory`, `Ingredient`, and `ProductBenefit`
tables so every candidate passed to the LLM reflects real-time pricing, discounts, and stock.
"""
from __future__ import annotations

from typing import Any

from django.db.models import Exists, F, OuterRef, Q

from apps.catalog.models import Inventory, Product
from apps.cms.models import WebsiteSettings
from .intent_parser import ParsedBeautyIntent

COMPLEMENTARY_ROUTINE_MAP: dict[str, list[str]] = {
    "CLEANSER": ["TONER", "ESSENCE_SERUM", "MOISTURIZER"],
    "TONER": ["ESSENCE_SERUM", "MOISTURIZER"],
    "ESSENCE_SERUM": ["MOISTURIZER", "SUNSCREEN"],
    "MOISTURIZER": ["CLEANSER", "ESSENCE_SERUM", "SUNSCREEN"],
    "SUNSCREEN": ["CLEANSER", "MOISTURIZER"],
    "HAIR_CLEANSER": ["HAIR_TREATMENT"],
    "HAIR_TREATMENT": ["HAIR_CLEANSER"],
    "MAKEUP": ["CLEANSER", "MOISTURIZER"],
    "SUPPLEMENT": ["ESSENCE_SERUM", "MOISTURIZER"],
}


def serialize_verified_product_card(
    product: Product,
    *,
    exchange_rate_uzs: str,
    reason_badge: str = "",
) -> dict[str, Any]:
    """
    Serializes a live `Product` ORM instance into an authoritative UI & RAG card.
    All prices, discounts, stock flags, and links come strictly from the database.
    """
    images = list(product.images.all())
    primary_img = next((img.image_url for img in images if img.is_primary), "") or (
        images[0].image_url if images else ""
    )

    variants = [v for v in product.variants.all() if v.is_active]
    default_variant = next((v for v in variants if v.is_default), None) or (
        variants[0] if variants else None
    )

    total_avail = 0
    in_stock = False
    for v in variants:
        inv = getattr(v, "inventory", None)
        if inv:
            avail = inv.available_quantity
            total_avail += avail
            if avail > 0 or inv.allow_backorder:
                in_stock = True

    key_ings = [ing.name for ing in product.key_ingredients.all()]
    bens = [b.name for b in product.benefits.all()]

    effective = default_variant.effective_price if default_variant else product.effective_price
    base = default_variant.price if default_variant else product.base_price
    has_disc = effective < base
    disc_pct = int(round(((base - effective) / base) * 100)) if has_disc and base > 0 else 0

    return {
        "id": str(product.id),
        "name": product.name,
        "slug": product.slug,
        "product_url": f"/product.html?slug={product.slug}",
        "brand": product.brand.name,
        "category": product.category.name,
        "routine_step": product.routine_step,
        "short_description": product.short_description,
        "usage_instructions": product.usage_instructions,
        "full_ingredients_text": product.full_ingredients_text,
        "key_ingredients": key_ings,
        "benefits": bens,
        "suitable_skin_types": product.suitable_skin_types or [],
        "suitable_hair_types": product.suitable_hair_types or [],
        "base_price": str(base),
        "effective_price": str(effective),
        "has_discount": has_disc,
        "discount_percentage": disc_pct,
        "currency": product.currency,
        "exchange_rate_uzs": exchange_rate_uzs,
        "average_rating": str(product.average_rating),
        "review_count": product.review_count,
        "primary_image_url": primary_img,
        "default_variant_id": str(default_variant.id) if default_variant else "",
        "default_variant_name": default_variant.name if default_variant else "",
        "in_stock": in_stock,
        "available_stock": total_avail,
        "reason_badge": reason_badge,
    }


def _base_in_stock_products_qs():
    in_stock_subq = Inventory.objects.filter(
        variant__product_id=OuterRef("pk"),
        variant__is_active=True,
    ).filter(Q(allow_backorder=True) | Q(quantity_on_hand__gt=F("quantity_reserved")))

    return (
        Product.objects.filter(is_active=True, brand__is_active=True, category__is_active=True)
        .annotate(has_available_stock=Exists(in_stock_subq))
        .filter(has_available_stock=True)
        .select_related("brand", "category", "category__parent")
        .prefetch_related("images", "variants__inventory", "key_ingredients", "benefits")
    )


def _score_product_for_intent(
    product: Product,
    intent: ParsedBeautyIntent,
    customer_profile: dict[str, Any],
) -> int:
    score = 0
    p_name_lower = product.name.lower()
    p_desc_lower = f"{product.short_description} {product.description}".lower()
    p_brand_lower = product.brand.name.lower()
    p_cat_slugs = {
        product.category.slug,
        product.category.parent.slug if product.category.parent_id else "",
    }
    p_ings_lower = " ".join(i.name.lower() for i in product.key_ingredients.all())
    p_full_inci_lower = (product.full_ingredients_text or "").lower()
    p_bens_lower = " ".join(b.name.lower() for b in product.benefits.all())

    # Strictly penalize/exclude products containing known customer allergens
    allergies = [str(a).strip().lower() for a in (customer_profile.get("ingredient_allergies") or []) if a]
    for allergen in allergies:
        if allergen and (allergen in p_ings_lower or allergen in p_full_inci_lower):
            return -999

    if intent.asks_discount:
        if product.has_discount:
            score += 40 + product.discount_percentage
        else:
            score -= 20

    for step in intent.routine_steps:
        if product.routine_step == step:
            score += 35

    for c_slug in intent.category_slugs:
        if c_slug in p_cat_slugs:
            score += 22

    target_skins = intent.skin_types or (
        [customer_profile["skin_type"]] if customer_profile.get("skin_type") else []
    )
    prod_skins = set(product.suitable_skin_types or [])
    for st in target_skins:
        if st in prod_skins:
            score += 28
        elif "ALL" in prod_skins or "NORMAL" in prod_skins:
            score += 6

    target_hairs = intent.hair_types or (
        [customer_profile["hair_type"]] if customer_profile.get("hair_type") else []
    )
    prod_hairs = set(product.suitable_hair_types or [])
    for ht in target_hairs:
        if ht in prod_hairs:
            score += 28

    for tok in intent.search_tokens:
        if tok in p_name_lower:
            score += 25
        elif tok in p_brand_lower:
            score += 18
        elif tok in p_ings_lower:
            score += 20
        elif tok in p_bens_lower:
            score += 16
        elif tok in p_desc_lower:
            score += 8

    # Quality & popularity tie-breaker
    score += min(10, int(float(product.average_rating) * 2))
    if product.is_featured:
        score += 3
    return score


def retrieve_rag_candidates(
    intent: ParsedBeautyIntent,
    *,
    customer_profile: dict[str, Any] | None = None,
    explicit_product_ids: list[str] | None = None,
    max_candidates: int = 6,
) -> dict[str, Any]:
    """
    Retrieves ranked in-stock candidate products + synergistic complementary routine
    products directly from PostgreSQL.
    """
    profile = customer_profile or {}
    site_settings = WebsiteSettings.get_solo()
    uzs_rate = str(site_settings.krw_to_uzs_rate)

    all_in_stock = list(_base_in_stock_products_qs())

    scored: list[tuple[int, Product]] = []
    explicit_set = {str(pid) for pid in (explicit_product_ids or []) if pid}

    for prod in all_in_stock:
        base_score = _score_product_for_intent(prod, intent, profile)
        if base_score < -100:
            continue  # Excluded due to customer allergen
        if str(prod.id) in explicit_set:
            base_score += 200
        scored.append((base_score, prod))

    scored.sort(
        key=lambda pair: (pair[0], float(pair[1].average_rating), pair[1].total_sold),
        reverse=True,
    )

    # Filter to positive matches if specific filters/tokens were requested; otherwise top-rated
    if intent.asks_discount:
        top_products = [p for sc, p in scored if p.has_discount][:max_candidates]
    elif (
        intent.routine_steps
        or intent.category_slugs
        or intent.skin_types
        or intent.hair_types
        or intent.search_tokens
        or explicit_set
    ):
        positive = [p for sc, p in scored if sc >= 15]
        top_products = (positive or [p for _, p in scored])[:max_candidates]
    else:
        top_products = [p for _, p in scored[:max_candidates]]

    top_ids = {p.id for p in top_products}

    # Retrieve complementary routine steps for the top candidate
    complementary_products: list[Product] = []
    if top_products:
        anchor = top_products[0]
        comp_steps = COMPLEMENTARY_ROUTINE_MAP.get(anchor.routine_step, [])
        if comp_steps:
            for _, cand in scored:
                if cand.id not in top_ids and cand.routine_step in comp_steps:
                    complementary_products.append(cand)
                    if len(complementary_products) >= 2:
                        break

    candidate_cards = [
        serialize_verified_product_card(p, exchange_rate_uzs=uzs_rate)
        for p in top_products
    ]
    complementary_cards = [
        serialize_verified_product_card(
            p,
            exchange_rate_uzs=uzs_rate,
            reason_badge="Complementary Step",
        )
        for p in complementary_products
    ]

    return {
        "exchange_rate_uzs": uzs_rate,
        "base_currency": site_settings.base_currency,
        "detected_intent": intent.to_dict(),
        "customer_profile": profile,
        "candidate_products": candidate_cards,
        "complementary_products": complementary_cards,
    }
