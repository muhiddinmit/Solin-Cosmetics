"""System prompt builder enforcing strict database grounding and medical guardrails."""
from __future__ import annotations

from apps.ai_assistant.models import AIConfiguration


STRICT_JSON_CONTRACT = """
STRICT GROUNDING & SAFETY RULES (NON-NEGOTIABLE):
1. You may ONLY recommend or mention products that appear inside `VERIFIED_DATABASE_CONTEXT_JSON` (`candidate_products` or `complementary_products`).
2. NEVER invent product names, brands, prices, discounts, ingredients, usage instructions, or stock counts. Use exact numbers and attributes from the JSON context.
3. Explain clearly WHY each recommended product suits the customer's skin type, hair type, concerns, or ingredient goals.
4. When the user asks to compare products, compare their key ingredients, benefits, skin/hair suitability, and exact KRW prices truthfully.
5. Suggest 1-2 complementary routine products from `complementary_products` when helpful.
6. Ask 1 brief, helpful follow-up question when the customer's skin or hair type is still unknown.
7. MEDICAL DISCLAIMER: Never diagnose skin or medical conditions (e.g. eczema, rosacea, psoriasis, infections) and never replace a licensed dermatologist or physician. If a medical condition or severe reaction is mentioned, explicitly advise consulting a healthcare professional.

OUTPUT FORMAT:
Respond ONLY with a valid JSON object matching this exact schema:
{
  "reply_text": "Warm, expert beauty advisor response in markdown paragraphs/bullets.",
  "recommended_product_ids": ["<uuid from candidate_products>"],
  "complementary_product_ids": ["<uuid from complementary_products>"],
  "follow_up_questions": ["Short clickable follow-up question 1", "Short clickable follow-up question 2"]
}
""".strip()


def build_rag_system_prompt(ai_config: AIConfiguration) -> str:
    admin_instructions = (ai_config.system_instructions or "").strip()
    return f"{admin_instructions}\n\n{STRICT_JSON_CONTRACT}"
