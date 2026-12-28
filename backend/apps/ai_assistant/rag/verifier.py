"""
Post-LLM Anti-Hallucination & Safety Verifier.
- Cross-checks every recommended/complementary UUID returned by an LLM against
  real active `Product` rows in PostgreSQL.
- Hydrates every UI product card & comparison table exclusively from live ORM records
  (zero trust in LLM-emitted prices, stock, URLs, or ingredients).
- Guarantees medical disclaimer inclusion whenever medical red-flag keywords appear.
"""
from __future__ import annotations

from typing import Any
from uuid import UUID

from apps.catalog.models import Product
from apps.cms.models import WebsiteSettings
from .intent_parser import ParsedBeautyIntent
from .retriever import serialize_verified_product_card

MEDICAL_DISCLAIMER_NOTE = (
    "\n\n*Care Note: Solin Beauty Concierge provides cosmetic product guidance only and "
    "does not diagnose medical skin conditions or replace advice from a licensed dermatologist or physician.*"
)


def _valid_uuids(raw_ids: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for item in raw_ids or []:
        try:
            norm = str(UUID(str(item).strip()))
        except (ValueError, TypeError):
            continue
        if norm not in seen:
            seen.add(norm)
            cleaned.append(norm)
    return cleaned


def build_comparison_matrix(cards: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(cards) < 2:
        return []
    pair = cards[:3]
    return [
        {
            "id": c["id"],
            "name": c["name"],
            "brand": c["brand"],
            "product_url": c["product_url"],
            "primary_image_url": c["primary_image_url"],
            "effective_price": c["effective_price"],
            "base_price": c["base_price"],
            "has_discount": c["has_discount"],
            "exchange_rate_uzs": c["exchange_rate_uzs"],
            "routine_step": (c.get("routine_step") or "").replace("_", " ").title(),
            "key_ingredients": ", ".join((c.get("key_ingredients") or [])[:4]) or "Botanical Blend",
            "benefits": ", ".join((c.get("benefits") or [])[:3]) or "Daily Nourishment",
            "suitability": ", ".join(
                c.get("suitable_skin_types") or c.get("suitable_hair_types") or ["All Types"]
            ),
            "average_rating": c["average_rating"],
            "in_stock": c["in_stock"],
            "default_variant_id": c["default_variant_id"],
        }
        for c in pair
    ]


def verify_and_hydrate_llm_output(
    *,
    reply_text: str,
    recommended_ids: list[str],
    complementary_ids: list[str],
    follow_up_questions: list[str],
    rag_context: dict[str, Any],
    intent: ParsedBeautyIntent,
) -> dict[str, Any]:
    """
    Strips any non-existent or inactive product IDs and builds verified product cards
    directly from PostgreSQL.
    """
    site_settings = WebsiteSettings.get_solo()
    uzs_rate = str(site_settings.krw_to_uzs_rate)

    valid_rec_uuids = _valid_uuids(recommended_ids)
    valid_comp_uuids = [u for u in _valid_uuids(complementary_ids) if u not in valid_rec_uuids]
    all_requested = valid_rec_uuids + valid_comp_uuids

    db_products_by_id: dict[str, Product] = {}
    if all_requested:
        qs = (
            Product.objects.filter(
                id__in=all_requested,
                is_active=True,
                brand__is_active=True,
                category__is_active=True,
            )
            .select_related("brand", "category")
            .prefetch_related("images", "variants__inventory", "key_ingredients", "benefits")
        )
        db_products_by_id = {str(p.id): p for p in qs}

    verified_primary_products = [
        db_products_by_id[uid] for uid in valid_rec_uuids if uid in db_products_by_id
    ]
    verified_comp_products = [
        db_products_by_id[uid] for uid in valid_comp_uuids if uid in db_products_by_id
    ]

    # If the LLM wrote a helpful answer mentioning retrieved products by name without echoing UUIDs,
    # match mentioned candidate products safely from the verified `rag_context`.
    if not verified_primary_products and rag_context.get("candidate_products"):
        lower_reply = (reply_text or "").lower()
        mentioned_ids = [
            c["id"]
            for c in rag_context["candidate_products"]
            if c["name"].lower() in lower_reply
        ][:3]
        if mentioned_ids:
            fallback_qs = (
                Product.objects.filter(id__in=mentioned_ids, is_active=True)
                .select_related("brand", "category")
                .prefetch_related("images", "variants__inventory", "key_ingredients", "benefits")
            )
            by_id = {str(p.id): p for p in fallback_qs}
            verified_primary_products = [by_id[mid] for mid in mentioned_ids if mid in by_id]

    primary_cards = [
        serialize_verified_product_card(
            p,
            exchange_rate_uzs=uzs_rate,
            reason_badge="Recommended Match",
        )
        for p in verified_primary_products[:4]
    ]
    comp_cards = [
        serialize_verified_product_card(
            p,
            exchange_rate_uzs=uzs_rate,
            reason_badge="Complementary Routine Step",
        )
        for p in verified_comp_products[:2]
    ]

    final_reply = (reply_text or "").strip()
    if intent.has_medical_concern:
        lower_txt = final_reply.lower()
        if "dermatologist" not in lower_txt and "physician" not in lower_txt and "healthcare" not in lower_txt:
            final_reply += MEDICAL_DISCLAIMER_NOTE

    comparison = build_comparison_matrix(primary_cards) if intent.is_comparison else []

    clean_follow_ups = [
        str(q).strip()[:140]
        for q in (follow_up_questions or [])
        if str(q).strip()
    ][:4]

    return {
        "reply_text": final_reply,
        "recommended_products_orm": verified_primary_products[:4] + verified_comp_products[:2],
        "recommended_cards": primary_cards,
        "complementary_cards": comp_cards,
        "all_cards": primary_cards + comp_cards,
        "comparison_matrix": comparison,
        "follow_up_questions": clean_follow_ups,
    }
