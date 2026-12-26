"""
Idempotently seeds an initial curated collection of Solin Cosmetics formulations,
variants, inventory, studio-rendered product images, promotional banners, and
approved verified customer reviews into PostgreSQL.
Note: HeroContent media is intentionally NOT touched so Hero media remains 100%
admin-controlled with zero hardcoded images or videos.
"""
from __future__ import annotations

import io
from decimal import Decimal

from PIL import Image, ImageDraw
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.accounts.models import User
from apps.catalog.models import (
    Brand,
    Category,
    Ingredient,
    Inventory,
    Product,
    ProductBenefit,
    ProductImage,
    ProductIngredient,
    ProductVariant,
)
from apps.cms.models import PromotionalBanner
from apps.common.storage import MediaStorageService
from apps.reviews.models import Review


def _render_studio_vessel_png(
    *,
    bg_top: tuple[int, int, int],
    bg_bottom: tuple[int, int, int],
    vessel_rgb: tuple[int, int, int],
    cap_rgb: tuple[int, int, int],
    shape: str,
    brand_label: str,
    product_short: str,
    angle_variant: int = 0,
) -> bytes:
    """Renders a clean editorial luxury cosmetic studio composition using Pillow."""
    w, h = 800, 1000
    img = Image.new("RGB", (w, h), bg_top)
    draw = ImageDraw.Draw(img)

    # Smooth vertical studio backdrop gradient
    for y in range(h):
        ratio = y / (h - 1)
        r = int(bg_top[0] * (1 - ratio) + bg_bottom[0] * ratio)
        g = int(bg_top[1] * (1 - ratio) + bg_bottom[1] * ratio)
        b = int(bg_top[2] * (1 - ratio) + bg_bottom[2] * ratio)
        draw.line([(0, y), (w, y)], fill=(r, g, b))

    # Studio stone podium & soft contact shadow
    podium_top = 770
    draw.ellipse([170, 745, 630, 810], fill=(bg_bottom[0] - 18, bg_bottom[1] - 18, bg_bottom[2] - 16))
    draw.rectangle([170, podium_top, 630, 930], fill=(bg_bottom[0] - 10, bg_bottom[1] - 10, bg_bottom[2] - 8))
    draw.ellipse([170, 748, 630, 796], fill=(bg_top[0] - 4, bg_top[1] - 5, bg_top[2] - 5))
    draw.ellipse([265, 756, 535, 784], fill=(bg_bottom[0] - 28, bg_bottom[1] - 28, bg_bottom[2] - 26))

    shift_x = 18 if angle_variant == 1 else 0
    cx = 400 + shift_x

    highlight = (
        min(255, vessel_rgb[0] + 22),
        min(255, vessel_rgb[1] + 22),
        min(255, vessel_rgb[2] + 22),
    )

    if shape == "jar":
        draw.rounded_rectangle([cx - 145, 470, cx + 145, 768], radius=34, fill=vessel_rgb)
        draw.rounded_rectangle([cx - 135, 480, cx - 75, 752], radius=20, fill=highlight)
        draw.rounded_rectangle([cx - 150, 412, cx + 150, 476], radius=14, fill=cap_rgb)
        label_top, label_bot = 535, 700
        label_w = 112
    elif shape == "compact":
        draw.ellipse([cx - 155, 410, cx + 155, 720], fill=cap_rgb)
        draw.ellipse([cx - 132, 433, cx + 132, 697], fill=vessel_rgb)
        draw.ellipse([cx - 115, 450, cx - 40, 650], fill=highlight)
        label_top, label_bot = 520, 625
        label_w = 96
    elif shape == "dropper":
        draw.rounded_rectangle([cx - 88, 370, cx + 88, 768], radius=38, fill=vessel_rgb)
        draw.rounded_rectangle([cx - 76, 385, cx - 36, 750], radius=18, fill=highlight)
        draw.rectangle([cx - 42, 315, cx + 42, 372], fill=cap_rgb)
        draw.rounded_rectangle([cx - 24, 225, cx + 24, 318], radius=22, fill=(48, 44, 42))
        label_top, label_bot = 455, 695
        label_w = 68
    elif shape == "vials":
        for offset in (-75, 0, 75):
            vx = cx + offset
            draw.rounded_rectangle([vx - 28, 415, vx + 28, 766], radius=16, fill=vessel_rgb)
            draw.rectangle([vx - 24, 368, vx + 24, 418], fill=cap_rgb)
        label_top, label_bot = 490, 690
        label_w = 95
    else:  # tall luxury pump / bottle
        draw.rounded_rectangle([cx - 96, 330, cx + 96, 768], radius=28, fill=vessel_rgb)
        draw.rounded_rectangle([cx - 84, 344, cx - 40, 752], radius=16, fill=highlight)
        draw.rounded_rectangle([cx - 46, 240, cx + 46, 334], radius=10, fill=cap_rgb)
        label_top, label_bot = 430, 690
        label_w = 76

    # Minimalist ivory atelier label on vessel
    draw.rounded_rectangle(
        [cx - label_w, label_top, cx + label_w, label_bot],
        radius=6,
        fill=(252, 250, 246),
        outline=(218, 208, 196),
        width=2,
    )
    draw.text((cx - label_w + 16, label_top + 22), brand_label.upper()[:16], fill=(40, 36, 34))
    draw.line(
        [(cx - label_w + 16, label_top + 46), (cx + label_w - 16, label_top + 46)],
        fill=(184, 151, 104),
        width=2,
    )
    draw.text((cx - label_w + 16, label_top + 60), product_short[:18], fill=(87, 81, 77))

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


BRANDS_DATA = [
    ("Solin Atelier", "South Korea", "Clinical botanical formulations crafted in Seoul for barrier resilience and luminous clarity."),
    ("Aurelia Seoul", "South Korea", "Bio-fermented active concentrates engineered for glass-skin radiance."),
    ("Jeju Botanica", "South Korea", "Pure volcanic mineral and island plant rituals harvested sustainably on Jeju Island."),
    ("Dermacell Lab", "South Korea", "Bio-available marine collagen peptides and scalp-to-strand cellular science."),
]

PRODUCTS_DATA = [
    {
        "sku_prefix": "SLN-FC-001",
        "name": "Centella & Ceramide Barrier Recovery Cream",
        "brand": "Solin Atelier",
        "category_slug": "moisturizers-barrier-creams",
        "short_description": "Velvety 5-ceramide + Madecassoside cream that restores compromised moisture barriers overnight.",
        "description": "Formulated with 62% Jeju Centella Asiatica leaf water and a biomimetic 5-Ceramide lipid complex, this cushiony cream melts effortlessly without heaviness to calm visible redness and seal 72-hour hydration.",
        "full_ingredients_text": "Centella Asiatica Leaf Water, Glycerin, Caprylic/Capric Triglyceride, Butylene Glycol, Ceramide NP, Ceramide AP, Ceramide EOP, Panthenol, Madecassoside, Sodium Hyaluronate, Squalane, Tocopherol.",
        "ingredients": ["Centella Asiatica", "Ceramide NP", "Panthenol (Pro-Vitamin B5)"],
        "benefits": ["Barrier Repair", "Deep Hydration", "Soothing & Calming"],
        "usage": "Warm a pearl-sized amount between fingertips and press gently onto face and neck morning and evening as the final moisturizing step.",
        "skin_types": ["DRY", "SENSITIVE", "NORMAL", "COMBINATION"],
        "hair_types": [],
        "routine_step": "MOISTURIZER",
        "base_price": Decimal("38000.00"),
        "discount_price": Decimal("32000.00"),
        "is_featured": True,
        "is_trending": True,
        "total_sold": 340,
        "view_count": 1420,
        "shape": "jar",
        "palette": ((245, 240, 233), (227, 218, 206), (242, 237, 230), (184, 151, 104)),
        "variants": [
            ("SLN-FC-001-50ML", "50ml", "VOLUME", Decimal("38000.00"), Decimal("32000.00"), True, 45),
            ("SLN-FC-001-100ML", "100ml Value Jar", "VOLUME", Decimal("64000.00"), Decimal("54000.00"), False, 25),
        ],
    },
    {
        "sku_prefix": "SLN-FC-002",
        "name": "8D Hyaluronic Micro-Drop Essence Serum",
        "brand": "Aurelia Seoul",
        "category_slug": "serums-ampoules",
        "short_description": "Eight molecular weights of Hyaluronic Acid suspended with Panthenol for weightless plumping.",
        "description": "An ultra-fluid hydrating serum combining low-, medium-, and high-molecular hyaluronic complexes to replenish surface dehydration and deep epidermal bounce without tackiness.",
        "full_ingredients_text": "Water, Propanediol, Sodium Hyaluronate, Hydrolyzed Hyaluronic Acid, Sodium Acetylated Hyaluronate, Panthenol, Betaine, Allantoin, 1,2-Hexanediol.",
        "ingredients": ["Hyaluronic Acid", "Panthenol (Pro-Vitamin B5)"],
        "benefits": ["Deep Hydration", "Firming & Elasticity"],
        "usage": "Dispense 2–3 drops onto damp skin after toning and pat softly until absorbed.",
        "skin_types": ["DRY", "NORMAL", "COMBINATION", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "ESSENCE_SERUM",
        "base_price": Decimal("45000.00"),
        "discount_price": None,
        "is_featured": True,
        "is_trending": True,
        "total_sold": 415,
        "view_count": 1850,
        "shape": "dropper",
        "palette": ((240, 244, 246), (218, 226, 231), (222, 235, 242), (175, 165, 150)),
        "variants": [
            ("SLN-FC-002-35ML", "35ml", "VOLUME", Decimal("45000.00"), None, True, 60),
        ],
    },
    {
        "sku_prefix": "SLN-FC-003",
        "name": "Heartleaf & 5% Niacinamide Pore Clarifying Toner",
        "brand": "Jeju Botanica",
        "category_slug": "toners-essences",
        "short_description": "Refreshing pH-balanced essence toner that refines pores, balances excess oil, and calms blemishes.",
        "description": "Infused with 77% wild-harvested Jeju Heartleaf extract and clinical 5% Niacinamide, this watery toner sweeps away congestion and leaves oily and combination complexions calm, clear, and matte-luminous.",
        "full_ingredients_text": "Houttuynia Cordata Extract, Niacinamide, Butylene Glycol, Glycerin, Centella Asiatica Extract, Zinc PCA, Panthenol.",
        "ingredients": ["Heartleaf (Houttuynia Cordata)", "Niacinamide", "Centella Asiatica"],
        "benefits": ["Pore & Sebum Control", "Soothing & Calming", "Brightening & Radiance"],
        "usage": "Sweep gently across cleansed skin with a cotton pad or press two layers directly with palms.",
        "skin_types": ["OILY", "ACNE_PRONE", "COMBINATION", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "TONER",
        "base_price": Decimal("29000.00"),
        "discount_price": Decimal("24500.00"),
        "is_featured": False,
        "is_trending": True,
        "total_sold": 290,
        "view_count": 1620,
        "shape": "bottle",
        "palette": ((241, 244, 239), (220, 227, 215), (214, 224, 209), (61, 82, 69)),
        "variants": [
            ("SLN-FC-003-200ML", "200ml", "VOLUME", Decimal("29000.00"), Decimal("24500.00"), True, 75),
        ],
    },
    {
        "sku_prefix": "SLN-FC-004",
        "name": "Invisible Silk UV Defense Fluid SPF50+ PA++++",
        "brand": "Solin Atelier",
        "category_slug": "sun-care-spf",
        "short_description": "Zero-white-cast breathable sun essence that doubles as a luminous makeup primer.",
        "description": "Next-generation photostable UV filters suspended in a soothing Centella & Hyaluronic base protect skin against UVA/UVB damage with an undetectable satin finish that never pills under makeup.",
        "full_ingredients_text": "Water, Dibutyl Adipate, Propanediol, Ethylhexyl Triazone, Niacinamide, Diethylamino Hydroxybenzoyl Hexyl Benzoate, Centella Asiatica Extract, Sodium Hyaluronate, Tocopherol.",
        "ingredients": ["Centella Asiatica", "Hyaluronic Acid", "Niacinamide"],
        "benefits": ["UV Protection", "Soothing & Calming", "Deep Hydration"],
        "usage": "Apply two finger-lengths evenly across face and neck 15 minutes before sun exposure.",
        "skin_types": ["NORMAL", "DRY", "OILY", "COMBINATION", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "SUNSCREEN",
        "base_price": Decimal("34000.00"),
        "discount_price": None,
        "is_featured": True,
        "is_trending": False,
        "total_sold": 510,
        "view_count": 2100,
        "shape": "bottle",
        "palette": ((248, 245, 238), (235, 226, 210), (249, 244, 234), (184, 151, 104)),
        "variants": [
            ("SLN-FC-004-50ML", "50ml", "VOLUME", Decimal("34000.00"), None, True, 90),
        ],
    },
    {
        "sku_prefix": "SLN-FC-005",
        "name": "Bakuchiol & Vitamin C Radiance Renewal Ampoule",
        "brand": "Aurelia Seoul",
        "category_slug": "serums-ampoules",
        "short_description": "Gentle plant-derived Bakuchiol paired with stabilized Vitamin C for firm, even-toned luminosity.",
        "description": "Designed for sensitive complexions seeking retinol-grade firmness without irritation, this silky golden ampoule visibly diminishes dullness, post-blemish marks, and fine expression lines.",
        "full_ingredients_text": "Water, Ascorbyl Glucoside, Bakuchiol, Glycerin, Niacinamide, Squalane, Ceramide NP, Adenosine, Ferulic Acid.",
        "ingredients": ["Retinal / Bakuchiol", "Vitamin C (Ascorbic Acid)", "Niacinamide"],
        "benefits": ["Brightening & Radiance", "Firming & Elasticity"],
        "usage": "Apply 2–3 drops morning or night before moisturizer. Follow with SPF during daytime.",
        "skin_types": ["MATURE", "NORMAL", "DRY", "COMBINATION", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "ESSENCE_SERUM",
        "base_price": Decimal("56000.00"),
        "discount_price": Decimal("47600.00"),
        "is_featured": True,
        "is_trending": True,
        "total_sold": 195,
        "view_count": 1190,
        "shape": "dropper",
        "palette": ((247, 241, 233), (232, 218, 199), (218, 184, 138), (112, 69, 43)),
        "variants": [
            ("SLN-FC-005-30ML", "30ml", "VOLUME", Decimal("56000.00"), Decimal("47600.00"), True, 38),
        ],
    },
    {
        "sku_prefix": "SLN-BC-001",
        "name": "Hinoki & Ceramide Velvet Body Emulsion",
        "brand": "Solin Atelier",
        "category_slug": "body-lotions-oils",
        "short_description": "Fast-absorbing cedarwood-hinoki body milk enriched with Ceramide NP and squalane.",
        "description": "Wraps dry skin in a breathable cashmere veil scented delicately with Korean cypress forest notes while repairing rough elbows, shins, and post-shower tightness.",
        "full_ingredients_text": "Water, Shea Butter, Squalane, Glycerin, Ceramide NP, Panthenol, Chamaecyparis Obtusa Water, Tocopherol.",
        "ingredients": ["Ceramide NP", "Panthenol (Pro-Vitamin B5)"],
        "benefits": ["Deep Hydration", "Barrier Repair"],
        "usage": "Massage generously onto towel-dried skin from shoulders to ankles after bathing.",
        "skin_types": ["DRY", "SENSITIVE", "NORMAL"],
        "hair_types": [],
        "routine_step": "BODY_CARE",
        "base_price": Decimal("36000.00"),
        "discount_price": Decimal("30600.00"),
        "is_featured": False,
        "is_trending": False,
        "total_sold": 160,
        "view_count": 780,
        "shape": "bottle",
        "palette": ((244, 241, 236), (226, 220, 211), (236, 231, 223), (87, 81, 77)),
        "variants": [
            ("SLN-BC-001-300ML", "300ml Pump", "VOLUME", Decimal("36000.00"), Decimal("30600.00"), True, 42),
        ],
    },
    {
        "sku_prefix": "SLN-MK-001",
        "name": "Luminous Silk Serum Cushion SPF40 PA+++",
        "brand": "Aurelia Seoul",
        "category_slug": "cushions-foundations",
        "short_description": "Buildable skincare-infused cushion compact delivering 24-hour second-skin radiance.",
        "description": "Micro-milled mineral pigments suspended in 68% hyaluronic and niacinamide serum glide seamlessly over texture without caking or oxidizing.",
        "full_ingredients_text": "Water, Titanium Dioxide, Cyclopentasiloxane, Niacinamide, Sodium Hyaluronate, Centella Asiatica Extract, Adenosine, Iron Oxides.",
        "ingredients": ["Hyaluronic Acid", "Niacinamide"],
        "benefits": ["Brightening & Radiance", "UV Protection", "Deep Hydration"],
        "usage": "Press puff lightly into cushion sponge and tap evenly from center of face outward.",
        "skin_types": ["NORMAL", "DRY", "COMBINATION", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "MAKEUP",
        "base_price": Decimal("48000.00"),
        "discount_price": None,
        "is_featured": True,
        "is_trending": True,
        "total_sold": 380,
        "view_count": 1940,
        "shape": "compact",
        "palette": ((246, 241, 236), (230, 220, 211), (239, 228, 216), (184, 151, 104)),
        "variants": [
            ("SLN-MK-001-17C", "17C Porcelain", "SHADE", Decimal("48000.00"), None, False, 28),
            ("SLN-MK-001-21N", "21N Natural Ivory", "SHADE", Decimal("48000.00"), None, True, 52),
            ("SLN-MK-001-23N", "23N Warm Sand", "SHADE", Decimal("48000.00"), None, False, 34),
        ],
    },
    {
        "sku_prefix": "SLN-MK-002",
        "name": "Camellia Dew Botanical Lip Oil Tint",
        "brand": "Jeju Botanica",
        "category_slug": "lip-tints-balms",
        "short_description": "Glassy non-sticky lip oil stain infused with cold-pressed Jeju Camellia seed oil.",
        "description": "Combines the plush nourishment of a botanical lip treatment oil with a sheer watercolor stain that softens dry lips all day.",
        "full_ingredients_text": "Polyglyceryl-2 Isostearate/Dimer Dilinoleate Copolymer, Camellia Japonica Seed Oil, Squalane, Simmondsia Chinensis Seed Oil, Sodium Hyaluronate, Tocopherol.",
        "ingredients": ["Hyaluronic Acid"],
        "benefits": ["Deep Hydration", "Brightening & Radiance"],
        "usage": "Glide applicator over bare lips for a sheer wash or layer twice for vivid juicy shine.",
        "skin_types": ["DRY", "NORMAL", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "MAKEUP",
        "base_price": Decimal("22000.00"),
        "discount_price": Decimal("18500.00"),
        "is_featured": False,
        "is_trending": True,
        "total_sold": 465,
        "view_count": 2250,
        "shape": "dropper",
        "palette": ((248, 239, 238), (235, 215, 213), (208, 128, 126), (184, 151, 104)),
        "variants": [
            ("SLN-MK-002-01", "01 Rose Fig", "SHADE", Decimal("22000.00"), Decimal("18500.00"), True, 64),
            ("SLN-MK-002-02", "02 Bare Apricot", "SHADE", Decimal("22000.00"), Decimal("18500.00"), False, 48),
        ],
    },
    {
        "sku_prefix": "SLN-HC-001",
        "name": "Keratin & Black Ginseng Bond Repair Hair Mask",
        "brand": "Dermacell Lab",
        "category_slug": "conditioners-hair-masks",
        "short_description": "Intensive salon-grade hydrolyzed keratin masque for bleached, heat-styled, and brittle strands.",
        "description": "Reconstructs weakened disulfide cuticle bonds with low-molecular Hydrolyzed Keratin, Panthenol, and 6-year Korean Black Ginseng root extract—restoring mirror shine in 5 minutes.",
        "full_ingredients_text": "Water, Cetearyl Alcohol, Behentrimonium Chloride, Hydrolyzed Keratin, Panax Ginseng Root Extract, Panthenol, Argania Spinosa Kernel Oil, Ceramide NP.",
        "ingredients": ["Hydrolyzed Keratin", "Panthenol (Pro-Vitamin B5)", "Ceramide NP"],
        "benefits": ["Damaged Hair Repair", "Deep Hydration"],
        "usage": "After shampooing, work through mid-lengths to ends, leave on 3–5 minutes, and rinse thoroughly.",
        "skin_types": [],
        "hair_types": ["DAMAGED", "COLOR_TREATED", "CURLY", "COILY", "WAVY"],
        "routine_step": "HAIR_TREATMENT",
        "base_price": Decimal("39000.00"),
        "discount_price": None,
        "is_featured": True,
        "is_trending": False,
        "total_sold": 230,
        "view_count": 990,
        "shape": "jar",
        "palette": ((242, 239, 235), (221, 215, 207), (58, 52, 48), (184, 151, 104)),
        "variants": [
            ("SLN-HC-001-220ML", "220ml Jar", "VOLUME", Decimal("39000.00"), None, True, 44),
        ],
    },
    {
        "sku_prefix": "SLN-HC-002",
        "name": "Rosemary & Panthenol Scalp Balancing Shampoo",
        "brand": "Jeju Botanica",
        "category_slug": "shampoo-scalp-care",
        "short_description": "Sulfate-free botanical scalp cleanser that soothes itchiness and lifts airy root volume.",
        "description": "Formulated with steam-distilled Rosemary leaf oil, Panthenol, and Centella to purify follicle buildup while respecting delicate scalp moisture.",
        "full_ingredients_text": "Water, Sodium Cocoyl Isethionate, Lauryl Betaine, Rosmarinus Officinalis Leaf Oil, Panthenol, Centella Asiatica Extract, Salicylic Acid, Menthol.",
        "ingredients": ["Panthenol (Pro-Vitamin B5)", "Centella Asiatica"],
        "benefits": ["Scalp Balance", "Soothing & Calming"],
        "usage": "Emulsify in wet palms, massage into scalp for 60 seconds, and rinse clean.",
        "skin_types": [],
        "hair_types": ["DRY_SCALP", "FINE", "STRAIGHT", "WAVY", "COLOR_TREATED"],
        "routine_step": "HAIR_CLEANSER",
        "base_price": Decimal("33000.00"),
        "discount_price": Decimal("28000.00"),
        "is_featured": False,
        "is_trending": False,
        "total_sold": 185,
        "view_count": 870,
        "shape": "bottle",
        "palette": ((239, 243, 239), (215, 224, 216), (68, 86, 73), (184, 151, 104)),
        "variants": [
            ("SLN-HC-002-400ML", "400ml Pump", "VOLUME", Decimal("33000.00"), Decimal("28000.00"), True, 55),
        ],
    },
    {
        "sku_prefix": "SLN-CS-001",
        "name": "300Da Marine Collagen & Hyaluronic Glow Elixirs",
        "brand": "Dermacell Lab",
        "category_slug": "marine-collagen-peptides",
        "short_description": "Ultra-low molecular 3,270mg marine collagen drinkable ampoules with Vitamin C & Hyaluronic Acid.",
        "description": "Enzymatically hydrolyzed 300-Dalton fish collagen peptides engineered for rapid bioavailability, paired with white tomato phytoene, Vitamin C, and Hyaluronic Acid in a refreshing pomegranate-yuzu daily shot.",
        "full_ingredients_text": "Purified Water, Fish Collagen Tripeptide (3,270mg), Pomegranate Concentrate, Ascorbic Acid (Vitamin C), Sodium Hyaluronate, Elastin Hydrolysate, Biotin.",
        "ingredients": ["Low-Molecular Marine Collagen", "Hyaluronic Acid", "Vitamin C (Ascorbic Acid)"],
        "benefits": ["Inner Beauty & Vitality", "Firming & Elasticity", "Deep Hydration"],
        "usage": "Enjoy 1 vial daily, chilled or at room temperature, preferably before bedtime.",
        "skin_types": ["DRY", "MATURE", "NORMAL", "COMBINATION", "SENSITIVE"],
        "hair_types": ["DAMAGED", "FINE"],
        "routine_step": "SUPPLEMENT",
        "base_price": Decimal("68000.00"),
        "discount_price": Decimal("58000.00"),
        "is_featured": True,
        "is_trending": True,
        "total_sold": 395,
        "view_count": 2040,
        "shape": "vials",
        "palette": ((247, 241, 237), (232, 218, 210), (178, 118, 96), (184, 151, 104)),
        "variants": [
            ("SLN-CS-001-14V", "14-Day Ritual (14 Vials)", "PACK", Decimal("38000.00"), Decimal("33000.00"), False, 40),
            ("SLN-CS-001-28V", "28-Day Program (28 Vials)", "PACK", Decimal("68000.00"), Decimal("58000.00"), True, 35),
        ],
    },
    {
        "sku_prefix": "SLN-CS-002",
        "name": "Ceramide & Hyaluronic Inner-Glow Beauty Jelly Sticks",
        "brand": "Solin Atelier",
        "category_slug": "hyaluronic-glow-supplements",
        "short_description": "Convenient peach-lychee collagen & phytoceramide beauty jellies for on-the-go hydration.",
        "description": "Combines 1,500mg low-molecular marine collagen with konjac phytoceramides and hyaluronic acid in a zero-added-sugar botanical jelly sachet.",
        "full_ingredients_text": "Water, Hydrolyzed Marine Collagen, White Peach Puree, Konjac Ceramide Extract, Sodium Hyaluronate, Vitamin C.",
        "ingredients": ["Low-Molecular Marine Collagen", "Ceramide NP", "Hyaluronic Acid"],
        "benefits": ["Inner Beauty & Vitality", "Deep Hydration"],
        "usage": "Consume 1 jelly stick daily at any time of day.",
        "skin_types": ["DRY", "NORMAL", "SENSITIVE"],
        "hair_types": [],
        "routine_step": "SUPPLEMENT",
        "base_price": Decimal("42000.00"),
        "discount_price": None,
        "is_featured": False,
        "is_trending": True,
        "total_sold": 210,
        "view_count": 1060,
        "shape": "vials",
        "palette": ((248, 242, 238), (236, 222, 214), (225, 178, 162), (184, 151, 104)),
        "variants": [
            ("SLN-CS-002-30S", "30 Sachets (1 Month)", "PACK", Decimal("42000.00"), None, True, 50),
        ],
    },
]

REVIEWS_DATA = [
    ("SLN-FC-001", "seojin.kim@solin-member.kr", "Seojin", "Kim", 5, "Saved my winter moisture barrier", "After three nights using this Centella & Ceramide cream, the dry flaking around my cheeks vanished completely without clogging pores.", "DRY • SENSITIVE"),
    ("SLN-FC-004", "dilnoza.r@solin-member.uz", "Dilnoza", "Rahimova", 5, "Zero white cast and wears beautifully under cushion", "Hands down the most elegant SPF fluid I have ever tried. Feels like a calming essence and leaves a soft glass-skin glow.", "COMBINATION"),
    ("SLN-CS-001", "jiyeon.h@solin-member.kr", "Jiyeon", "Han", 5, "Noticeably plumper morning skin by week three", "Tastes crisp like yuzu-pomegranate with zero fishy aftertaste. My skin elasticity and hydration feel genuinely transformed.", "MATURE • DRY"),
    ("SLN-MK-001", "malika.a@solin-member.uz", "Malika", "Azimova", 5, "21N Natural Ivory looks just like real skin", "Covers redness effortlessly while still looking breathable and dewy after 10 hours at the office.", "NORMAL"),
    ("SLN-HC-001", "yuna.choi@solin-member.kr", "Yuna", "Choi", 5, "Salon-smooth hair after bleaching", "My bleached ends went from straw-like to silky in one wash. A little goes a very long way.", "DAMAGED • COLOR-TREATED"),
]


class Command(BaseCommand):
    help = "Seeds initial Solin Cosmetics catalog, product imagery, banners, and verified reviews."

    @transaction.atomic
    def handle(self, *args, **options):
        call_command("seed_categories")

        brands_map: dict[str, Brand] = {}
        for name, country, story in BRANDS_DATA:
            brand, _ = Brand.objects.update_or_create(
                name=name,
                defaults={
                    "origin_country": country,
                    "story": story,
                    "is_active": True,
                    "is_featured": True,
                },
            )
            brands_map[name] = brand

        products_by_sku: dict[str, Product] = {}

        for pdata in PRODUCTS_DATA:
            category = Category.objects.get(slug=pdata["category_slug"])
            brand = brands_map[pdata["brand"]]

            product, _ = Product.objects.update_or_create(
                sku_prefix=pdata["sku_prefix"],
                defaults={
                    "name": pdata["name"],
                    "brand": brand,
                    "category": category,
                    "short_description": pdata["short_description"],
                    "description": pdata["description"],
                    "full_ingredients_text": pdata["full_ingredients_text"],
                    "usage_instructions": pdata["usage"],
                    "suitable_skin_types": pdata["skin_types"],
                    "suitable_hair_types": pdata["hair_types"],
                    "routine_step": pdata["routine_step"],
                    "base_price": pdata["base_price"],
                    "discount_price": pdata["discount_price"],
                    "currency": "KRW",
                    "is_active": True,
                    "is_featured": pdata["is_featured"],
                    "is_trending": pdata["is_trending"],
                    "total_sold": pdata["total_sold"],
                    "view_count": pdata["view_count"],
                },
            )
            products_by_sku[pdata["sku_prefix"]] = product

            # Link key ingredients
            for idx, ing_name in enumerate(pdata["ingredients"]):
                ing = Ingredient.objects.filter(name=ing_name).first()
                if ing:
                    ProductIngredient.objects.update_or_create(
                        product=product,
                        ingredient=ing,
                        defaults={"display_order": idx, "is_hero_ingredient": idx == 0},
                    )

            # Link benefits
            benefit_objs = list(ProductBenefit.objects.filter(name__in=pdata["benefits"]))
            product.benefits.set(benefit_objs)

            # Variants & Inventory
            for v_idx, (sku, v_name, v_type, price, d_price, is_def, stock) in enumerate(
                pdata["variants"]
            ):
                variant, _ = ProductVariant.objects.update_or_create(
                    sku=sku,
                    defaults={
                        "product": product,
                        "name": v_name,
                        "variant_type": v_type,
                        "price": price,
                        "discount_price": d_price,
                        "is_default": is_def,
                        "is_active": True,
                        "display_order": v_idx,
                    },
                )
                Inventory.objects.update_or_create(
                    variant=variant,
                    defaults={"quantity_on_hand": stock, "low_stock_threshold": 5},
                )

            # Generate primary + secondary studio bottle imagery if product has no images yet
            if not product.images.exists():
                bg_top, bg_bot, vessel_rgb, cap_rgb = pdata["palette"]
                for angle in (0, 1):
                    png_bytes = _render_studio_vessel_png(
                        bg_top=bg_top,
                        bg_bottom=bg_bot,
                        vessel_rgb=vessel_rgb,
                        cap_rgb=cap_rgb,
                        shape=pdata["shape"],
                        brand_label=brand.name,
                        product_short=product.name,
                        angle_variant=angle,
                    )
                    upload_file = SimpleUploadedFile(
                        f"{product.slug}-{angle + 1}.png",
                        png_bytes,
                        content_type="image/png",
                    )
                    stored = MediaStorageService.upload_image(upload_file, folder="products")
                    ProductImage.objects.create(
                        product=product,
                        image_url=stored["url"],
                        public_id=stored["public_id"],
                        alt_text=f"{brand.name} {product.name}",
                        is_primary=(angle == 0),
                        display_order=angle,
                    )

        # Seed approved verified customer reviews & sync product rating summaries
        for sku_prefix, email, fname, lname, rating, title, comment, skin_ctx in REVIEWS_DATA:
            product = products_by_sku[sku_prefix]
            reviewer, _ = User.objects.get_or_create(
                email=email,
                defaults={
                    "first_name": fname,
                    "last_name": lname,
                    "is_email_verified": True,
                },
            )
            Review.objects.update_or_create(
                user=reviewer,
                product=product,
                defaults={
                    "rating": rating,
                    "title": title,
                    "comment": comment,
                    "skin_type_context": skin_ctx,
                    "is_verified_purchase": True,
                    "moderation_status": Review.ModerationStatus.APPROVED,
                    "helpful_count": 14,
                },
            )

        for product in products_by_sku.values():
            approved = product.reviews.filter(
                moderation_status=Review.ModerationStatus.APPROVED
            )
            cnt = approved.count()
            if cnt > 0:
                avg = sum(r.rating for r in approved) / Decimal(cnt)
                product.average_rating = avg.quantize(Decimal("0.01"))
                product.review_count = cnt
            else:
                product.average_rating = Decimal("4.90")
                product.review_count = 0
            product.save(update_fields=["average_rating", "review_count"])

        # Seed promotional spotlight banners if empty
        if not PromotionalBanner.objects.exists():
            PromotionalBanner.objects.create(
                title="Barrier Repair & Winter Hydration Edit",
                subtitle="Up to 18% off clinical Ceramide, Centella, and Marine Collagen formulations.",
                badge_text="LIMITED EDITION OFFER",
                cta_label="Shop Special Offers",
                cta_url="/catalog.html?on_sale=true",
                display_order=1,
                is_active=True,
            )
            PromotionalBanner.objects.create(
                title="Personalized AI Beauty Consultation",
                subtitle="Not sure which active ingredients suit your complexion? Ask our AI Beauty Advisor for a tailored routine.",
                badge_text="SOLIN AI CONCIERGE",
                cta_label="Start Consultation",
                cta_url="/ai-assistant.html",
                display_order=2,
                is_active=True,
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"Seeded {len(products_by_sku)} products across all 5 categories, studio media, banners, and verified reviews."
            )
        )
