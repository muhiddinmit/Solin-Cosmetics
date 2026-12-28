"""
Deterministic Database-Grounded RAG Beauty Advisor Provider.
Used automatically when external LLM API keys (Gemini / OpenAI / Anthropic) are
not yet populated in `.env`, or as a resilient zero-downtime fallback on upstream
network errors. Synthesizes answers strictly from retrieved PostgreSQL products.
"""
from __future__ import annotations

from typing import Any

from .base import BaseLLMProvider, LLMResponse


class DatabaseGroundedAdvisorProvider(BaseLLMProvider):
    provider_code = "database_rag"

    def is_configured(self) -> bool:
        return True

    def generate_structured_advice(
        self,
        *,
        system_prompt: str,
        conversation_messages: list[dict[str, str]],
        rag_context: dict[str, Any],
        model_name: str,
        temperature: float,
        max_tokens: int,
    ) -> LLMResponse:
        intent = rag_context.get("detected_intent") or {}
        candidates = rag_context.get("candidate_products") or []
        complementary = rag_context.get("complementary_products") or []
        profile = rag_context.get("customer_profile") or {}

        paragraphs: list[str] = []

        if intent.get("has_medical_concern"):
            paragraphs.append(
                "**Important Care Note:** While I can suggest gentle, barrier-supportive cosmetic formulations from our catalog, I am an AI beauty advisor and cannot diagnose skin conditions or replace a board-certified dermatologist or physician. Please consult a healthcare professional for persistent irritation, prescription interactions, or medical skin concerns."
            )

        selected = candidates[:3]
        rec_ids = [p["id"] for p in selected]
        comp_ids = [c["id"] for c in complementary[:2] if c["id"] not in rec_ids]

        if not selected:
            paragraphs.append(
                "I searched our live Solin Cosmetics catalog, and we don't currently have an in-stock formulation matching all of those exact criteria. Could you share whether you're looking for **face care, hair care, body care, makeup, or collagen supplements**, as well as your skin or hair type?"
            )
            return LLMResponse(
                reply_text="\n\n".join(paragraphs),
                recommended_product_ids=[],
                complementary_product_ids=[],
                follow_up_questions=[
                    "Which moisturizer is suitable for dry skin?",
                    "Recommend gentle skincare products for sensitive skin.",
                    "What products are currently discounted?",
                ],
                provider_used=self.provider_code,
                model_used="postgres-rag-concierge-v1",
            )

        # Comparison mode
        if intent.get("is_comparison") and len(selected) >= 2:
            p1, p2 = selected[0], selected[1]
            rec_ids = [p1["id"], p2["id"]]
            paragraphs.append(
                f"Here is a direct side-by-side comparison of **{p1['name']}** ({p1['brand']}) and **{p2['name']}** ({p2['brand']}) from our catalog:"
            )
            paragraphs.append(
                f"• **{p1['name']}** — Priced at **₩{int(float(p1['effective_price'])):,}**"
                + (
                    f" (discounted from ₩{int(float(p1['base_price'])):,})"
                    if p1.get("has_discount")
                    else ""
                )
                + f". Formulated with {', '.join(p1.get('key_ingredients') or ['botanical actives'])} for {', '.join(p1.get('benefits') or ['daily care'])}. Best suited for {', '.join(p1.get('suitable_skin_types') or p1.get('suitable_hair_types') or ['all types'])}."
            )
            paragraphs.append(
                f"• **{p2['name']}** — Priced at **₩{int(float(p2['effective_price'])):,}**"
                + (
                    f" (discounted from ₩{int(float(p2['base_price'])):,})"
                    if p2.get("has_discount")
                    else ""
                )
                + f". Features {', '.join(p2.get('key_ingredients') or ['targeted actives'])} focusing on {', '.join(p2.get('benefits') or ['targeted nourishment'])}. Suited for {', '.join(p2.get('suitable_skin_types') or p2.get('suitable_hair_types') or ['all types'])}."
            )
        elif intent.get("asks_discount"):
            paragraphs.append(
                "Here are our top currently discounted formulations available in stock right now:"
            )
            for p in selected:
                paragraphs.append(
                    f"• **{p['name']}** by *{p['brand']}* — Now **₩{int(float(p['effective_price'])):,}** (Save {p.get('discount_percentage', 0)}% off ₩{int(float(p['base_price'])):,}). {p.get('short_description') or ''}"
                )
        elif intent.get("asks_usage_or_ingredients"):
            top = selected[0]
            paragraphs.append(
                f"For **{top['name']}** (*{top['brand']}*), here are the verified formulation and application details from our product dossier:"
            )
            if top.get("key_ingredients"):
                paragraphs.append(
                    f"• **Key Actives:** {', '.join(top['key_ingredients'])}"
                    + (
                        f" — Full INCI: {top['full_ingredients_text']}"
                        if top.get("full_ingredients_text")
                        else ""
                    )
                )
            if top.get("usage_instructions"):
                paragraphs.append(f"• **How to Apply:** {top['usage_instructions']}")
        else:
            target_tags = (
                intent.get("skin_types")
                or intent.get("hair_types")
                or ([profile["skin_type"]] if profile.get("skin_type") else [])
            )
            intro_focus = (
                f" tailored for **{', '.join(t.replace('_', ' ').lower() for t in target_tags)}** concerns"
                if target_tags
                else ""
            )
            paragraphs.append(
                f"Based on our live catalog, I curated these formulations{intro_focus}:"
            )
            for p in selected:
                ing_txt = (
                    f" featuring **{', '.join(p['key_ingredients'][:3])}**"
                    if p.get("key_ingredients")
                    else ""
                )
                ben_txt = (
                    f" to support **{', '.join(p['benefits'][:2]).lower()}**"
                    if p.get("benefits")
                    else ""
                )
                paragraphs.append(
                    f"• **{p['name']}** (*{p['brand']}*, ₩{int(float(p['effective_price'])):,}){ing_txt}{ben_txt}. {p.get('short_description') or ''}"
                )

        # Complementary routine recommendation
        if comp_ids:
            comp_objs = [c for c in complementary if c["id"] in comp_ids]
            comp_names = ", ".join(f"**{c['name']}**" for c in comp_objs)
            paragraphs.append(
                f"**Complementary Routine Pairing:** To round out your regimen, consider pairing with {comp_names} as a synergistic next step."
            )

        # Clarifying follow-up question if skin/hair profile is still open
        follow_ups: list[str] = []
        if not intent.get("skin_types") and not intent.get("hair_types") and not profile.get("skin_type"):
            paragraphs.append(
                "To refine these picks further, what is your primary skin or hair type (for example, dry, oily, sensitive, or damaged hair), and are there any ingredients you prefer to avoid?"
            )
            follow_ups.append("My skin is dry and sensitive.")
            follow_ups.append("My skin is oily and acne-prone.")
        else:
            if len(selected) >= 2:
                follow_ups.append(f"Compare {selected[0]['name']} and {selected[1]['name']}.")
            follow_ups.append(f"How do I use {selected[0]['name']} in my routine?")
            follow_ups.append("What products are currently discounted?")

        return LLMResponse(
            reply_text="\n\n".join(paragraphs),
            recommended_product_ids=rec_ids,
            complementary_product_ids=comp_ids,
            follow_up_questions=follow_ups[:3],
            provider_used=self.provider_code,
            model_used="postgres-rag-concierge-v1",
        )
