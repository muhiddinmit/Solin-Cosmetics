"""
Idempotently seeds the 5 core Solin Cosmetics categories, subcategories,
core active ingredients, beauty benefits, and singleton CMS/AI settings.
All seeded records remain 100% editable and deletable in the Admin Dashboard.
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.ai_assistant.models import AIConfiguration
from apps.catalog.models import Category, Ingredient, ProductBenefit
from apps.cms.models import AboutPageContent, HeroContent, WebsiteSettings


CORE_CATEGORY_TREE = [
    {
        "name": "Face Care",
        "slug": "face-care",
        "description": "Dermatologist-tested cleansers, toners, concentrated serums, barrier creams, and daily UV defense.",
        "is_featured": True,
        "subcategories": [
            ("Cleansers & Oils", "cleansers-oils"),
            ("Toners & Essences", "toners-essences"),
            ("Serums & Ampoules", "serums-ampoules"),
            ("Moisturizers & Barrier Creams", "moisturizers-barrier-creams"),
            ("Sun Care & SPF", "sun-care-spf"),
            ("Sheet Masks & Treatments", "sheet-masks-treatments"),
        ],
    },
    {
        "name": "Body Care",
        "slug": "body-care",
        "description": "Silky body washes, ceramide lotions, botanical scrubs, and nourishing hand & body rituals.",
        "is_featured": True,
        "subcategories": [
            ("Body Wash & Cleansers", "body-wash-cleansers"),
            ("Body Lotions & Oils", "body-lotions-oils"),
            ("Exfoliators & Scrubs", "body-exfoliators-scrubs"),
            ("Hand & Foot Care", "hand-foot-care"),
        ],
    },
    {
        "name": "Makeup",
        "slug": "makeup",
        "description": "Breathable cushion foundations, luminous lip tints, velvet blushes, and skin-caring color artistry.",
        "is_featured": True,
        "subcategories": [
            ("Cushions & Foundations", "cushions-foundations"),
            ("Lip Tints & Balms", "lip-tints-balms"),
            ("Eyes & Brows", "eyes-brows"),
            ("Cheeks & Highlighters", "cheeks-highlighters"),
        ],
    },
    {
        "name": "Hair Care",
        "slug": "hair-care",
        "description": "Peptide scalp cleansers, keratin bond treatments, and lightweight botanical hair elixirs.",
        "is_featured": True,
        "subcategories": [
            ("Shampoo & Scalp Care", "shampoo-scalp-care"),
            ("Conditioners & Hair Masks", "conditioners-hair-masks"),
            ("Hair Serums & Oils", "hair-serums-oils"),
        ],
    },
    {
        "name": "Collagen & Supplements",
        "slug": "collagen-supplements",
        "description": "Low-molecular marine collagen peptides, hyaluronic inner-beauty jellies, and antioxidant vitality.",
        "is_featured": True,
        "subcategories": [
            ("Marine Collagen Peptides", "marine-collagen-peptides"),
            ("Hyaluronic & Glow Supplements", "hyaluronic-glow-supplements"),
            ("Daily Wellness & Probiotics", "daily-wellness-probiotics"),
        ],
    },
]

CORE_INGREDIENTS = [
    ("Centella Asiatica", "Centella Asiatica Extract", "Calms redness and reinforces skin barrier recovery."),
    ("Hyaluronic Acid", "Sodium Hyaluronate", "Multi-depth moisture binding for plump, dewy hydration."),
    ("Niacinamide", "Niacinamide", "Refines pores, balances sebum, and visibly brightens uneven tone."),
    ("Ceramide NP", "Ceramide NP", "Replenishes intercellular lipids to prevent moisture loss."),
    ("Low-Molecular Marine Collagen", "Hydrolyzed Collagen", "Supports skin elasticity and inner dermal firmness."),
    ("Panthenol (Pro-Vitamin B5)", "Panthenol", "Soothes sensitivity and strengthens damaged skin or hair cuticles."),
    ("Vitamin C (Ascorbic Acid)", "Ascorbic Acid", "Antioxidant radiance booster targeting dullness and dark spots."),
    ("Retinal / Bakuchiol", "Bakuchiol", "Gentle cellular renewal for fine lines and smooth texture."),
    ("Hydrolyzed Keratin", "Hydrolyzed Keratin", "Rebuilds brittle, heat-styled, and color-treated hair fibers."),
    ("Heartleaf (Houttuynia Cordata)", "Houttuynia Cordata Extract", "Clarifies blemish-prone and reactive complexions."),
]

CORE_BENEFITS = [
    "Deep Hydration",
    "Barrier Repair",
    "Soothing & Calming",
    "Brightening & Radiance",
    "Pore & Sebum Control",
    "Firming & Elasticity",
    "UV Protection",
    "Damaged Hair Repair",
    "Scalp Balance",
    "Inner Beauty & Vitality",
]


class Command(BaseCommand):
    help = "Seeds core beauty categories, ingredients, benefits, and singleton CMS configs."

    @transaction.atomic
    def handle(self, *args, **options):
        for idx, cat_data in enumerate(CORE_CATEGORY_TREE, start=1):
            parent, _ = Category.objects.update_or_create(
                slug=cat_data["slug"],
                defaults={
                    "name": cat_data["name"],
                    "description": cat_data["description"],
                    "display_order": idx,
                    "is_featured": cat_data["is_featured"],
                    "is_active": True,
                    "parent": None,
                },
            )
            for sub_idx, (sub_name, sub_slug) in enumerate(cat_data["subcategories"], start=1):
                Category.objects.update_or_create(
                    slug=sub_slug,
                    defaults={
                        "name": sub_name,
                        "parent": parent,
                        "display_order": sub_idx,
                        "is_active": True,
                    },
                )

        for name, inci, summary in CORE_INGREDIENTS:
            Ingredient.objects.get_or_create(
                name=name,
                defaults={
                    "inci_name": inci,
                    "function_summary": summary,
                    "is_featured_filter": True,
                },
            )

        for benefit_name in CORE_BENEFITS:
            ProductBenefit.objects.get_or_create(name=benefit_name)

        HeroContent.get_solo()
        WebsiteSettings.get_solo()
        AboutPageContent.get_solo()
        AIConfiguration.get_solo()

        self.stdout.write(
            self.style.SUCCESS(
                "Successfully ensured 5 core categories, subcategories, ingredients, benefits, and CMS singletons."
            )
        )
