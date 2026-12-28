"""
Natural-language beauty intent & preference parser for RAG pre-filtering.
Extracts skin types, hair types, routine steps, category focus, discount queries,
comparison requests, ingredient/usage questions, and medical-advice red flags.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


SKIN_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "DRY": ("dry skin", "dehydrated", "flaky", "tight skin", "dryness", "dry "),
    "OILY": ("oily", "sebum", "greasy", "shine control", "excess oil"),
    "COMBINATION": ("combination", "t-zone", "combo skin"),
    "SENSITIVE": ("sensitive", "redness", "irritat", "gentle", "reactive", "soothing", "calming"),
    "ACNE_PRONE": ("acne", "blemish", "breakout", "clogged pore", "comedon", "pimple"),
    "MATURE": ("mature", "anti-aging", "anti aging", "wrinkle", "fine line", "firming", "elasticity"),
    "NORMAL": ("normal skin",),
}

HAIR_TYPE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "DAMAGED": ("damaged hair", "split end", "brittle", "breakage", "heat damage", "bleached", "repair hair"),
    "COLOR_TREATED": ("color-treated", "color treated", "dyed hair", "colored hair"),
    "DRY_SCALP": ("dry scalp", "itchy scalp", "flaky scalp", "scalp"),
    "FINE": ("fine hair", "thin hair", "flat hair", "volume"),
    "CURLY": ("curly", "curls"),
    "WAVY": ("wavy",),
    "COILY": ("coily",),
}

ROUTINE_STEP_KEYWORDS: dict[str, tuple[str, ...]] = {
    "MOISTURIZER": ("moisturizer", "cream", "gel cream", "barrier cream", "lotion"),
    "CLEANSER": ("cleanser", "face wash", "cleansing", "foam", "micellar"),
    "TONER": ("toner", "mist", "essence toner", "pad"),
    "ESSENCE_SERUM": ("serum", "ampoule", "essence", "drop"),
    "SUNSCREEN": ("sunscreen", "spf", "sunblock", "uv ", "sun cream"),
    "EYE_CARE": ("eye cream", "under eye", "dark circle"),
    "MASK_EXFOLIATOR": ("mask", "exfoliat", "peel", "scrub"),
    "HAIR_CLEANSER": ("shampoo", "scalp wash"),
    "HAIR_TREATMENT": ("conditioner", "hair mask", "hair oil", "hair treatment", "keratin"),
    "BODY_CARE": ("body", "hand cream", "body wash", "body lotion", "body scrub"),
    "MAKEUP": ("makeup", "cushion", "foundation", "lip", "tint", "lipstick", "blush", "concealer"),
    "SUPPLEMENT": ("collagen", "supplement", "peptide drink", "inner beauty", "jelly", "vitamin"),
}

CATEGORY_SLUG_HINTS: dict[str, tuple[str, ...]] = {
    "face-care": ("skincare", "skin care", "face", "moisturizer", "serum", "cleanser", "toner", "sunscreen"),
    "body-care": ("body", "body wash", "body lotion", "hand"),
    "makeup": ("makeup", "cushion", "lip", "tint", "foundation"),
    "hair-care": ("hair", "shampoo", "conditioner", "scalp"),
    "collagen-supplements": ("collagen", "supplement", "inner beauty", "edible"),
}

MEDICAL_RED_FLAG_KEYWORDS = (
    "eczema",
    "psoriasis",
    "rosacea",
    "dermatitis",
    "cystic",
    "infection",
    "fungal",
    "diagnos",
    "prescription",
    "tretinoin",
    "accutane",
    "isotretinoin",
    "steroid",
    "medical",
    "disease",
    "cure ",
    "heal my",
    "allergic reaction",
    "rash",
    "bleeding",
)

DISCOUNT_KEYWORDS = (
    "discount",
    "on sale",
    "sale",
    "special offer",
    "deal",
    "promo",
    "cheaper",
    "markdown",
)

COMPARISON_KEYWORDS = (
    "compare",
    "comparison",
    "difference between",
    " vs ",
    " versus ",
    "which one is better",
    "or the",
)

INGREDIENT_USAGE_KEYWORDS = (
    "ingredient",
    "inci",
    "contain",
    "how to use",
    "how do i use",
    "how to apply",
    "when to apply",
    "routine order",
    "usage",
    "percentage",
)

STOPWORDS = {
    "which", "what", "where", "when", "recommend", "suitable", "good", "best",
    "products", "product", "for", "with", "that", "this", "these", "those",
    "have", "you", "your", "please", "tell", "about", "compare", "two", "and",
    "the", "are", "currently", "from", "solin", "cosmetics", "need", "want",
    "looking", "can", "some", "any", "skin", "hair", "care",
}


@dataclass
class ParsedBeautyIntent:
    raw_query: str
    skin_types: list[str] = field(default_factory=list)
    hair_types: list[str] = field(default_factory=list)
    routine_steps: list[str] = field(default_factory=list)
    category_slugs: list[str] = field(default_factory=list)
    asks_discount: bool = False
    is_comparison: bool = False
    asks_usage_or_ingredients: bool = False
    has_medical_concern: bool = False
    search_tokens: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "skin_types": self.skin_types,
            "hair_types": self.hair_types,
            "routine_steps": self.routine_steps,
            "category_slugs": self.category_slugs,
            "asks_discount": self.asks_discount,
            "is_comparison": self.is_comparison,
            "asks_usage_or_ingredients": self.asks_usage_or_ingredients,
            "has_medical_concern": self.has_medical_concern,
            "search_tokens": self.search_tokens,
        }


def parse_beauty_intent(message: str, prior_context: dict | None = None) -> ParsedBeautyIntent:
    text = f" {(message or '').strip().lower()} "
    prior = prior_context or {}

    skin_types = [
        code
        for code, phrases in SKIN_TYPE_KEYWORDS.items()
        if any(p in text for p in phrases)
    ]
    hair_types = [
        code
        for code, phrases in HAIR_TYPE_KEYWORDS.items()
        if any(p in text for p in phrases)
    ]
    routine_steps = [
        code
        for code, phrases in ROUTINE_STEP_KEYWORDS.items()
        if any(p in text for p in phrases)
    ]
    category_slugs = [
        slug
        for slug, phrases in CATEGORY_SLUG_HINTS.items()
        if any(p in text for p in phrases)
    ]

    # Inherit remembered skin/hair type from conversation memory when not contradicted
    if not skin_types and not hair_types and prior.get("remembered_skin_types"):
        if not any(s in {"HAIR_CLEANSER", "HAIR_TREATMENT", "SUPPLEMENT"} for s in routine_steps):
            skin_types = list(prior["remembered_skin_types"])[:2]
    if not hair_types and prior.get("remembered_hair_types"):
        if any(s in {"HAIR_CLEANSER", "HAIR_TREATMENT"} for s in routine_steps):
            hair_types = list(prior["remembered_hair_types"])[:2]

    asks_discount = any(k in text for k in DISCOUNT_KEYWORDS)
    is_comparison = any(k in text for k in COMPARISON_KEYWORDS)
    asks_usage = any(k in text for k in INGREDIENT_USAGE_KEYWORDS)
    has_medical = any(k in text for k in MEDICAL_RED_FLAG_KEYWORDS)

    words = re.findall(r"[a-z0-9\-]{3,}", text)
    tokens = [w for w in words if w not in STOPWORDS][:10]

    return ParsedBeautyIntent(
        raw_query=(message or "").strip(),
        skin_types=skin_types,
        hair_types=hair_types,
        routine_steps=routine_steps,
        category_slugs=category_slugs,
        asks_discount=asks_discount,
        is_comparison=is_comparison,
        asks_usage_or_ingredients=asks_usage,
        has_medical_concern=has_medical,
        search_tokens=tokens,
    )
