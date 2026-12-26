"""
Admin-managed HeroContent (never hardcoded), WebsiteSettings (including KRW + ~UZS rates),
PromotionalBanner, AboutPageContent, ContactMessage, and NewsletterSubscriber models.
"""
from __future__ import annotations

from decimal import Decimal
from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.common.models import TimeStampedUUIDModel


class HeroContent(TimeStampedUUIDModel):
    """
    100% database-driven Hero Banner configuration.
    Supports uploaded image or video replacement, live preview, deletion,
    adjustable overlay opacity, and editable headlines & CTA buttons.
    NEVER uses hardcoded image or video paths.
    """

    class MediaType(models.TextChoices):
        NONE = "NONE", "Editorial Gradient Only (No Media)"
        IMAGE = "IMAGE", "Background Image"
        VIDEO = "VIDEO", "Background Video"

    class Alignment(models.TextChoices):
        LEFT = "LEFT", "Left"
        CENTER = "CENTER", "Center"
        RIGHT = "RIGHT", "Right"

    singleton_key = models.CharField(max_length=20, default="primary", unique=True)
    eyebrow_text = models.CharField(
        max_length=100,
        default="SOLIN BOTANICAL SCIENCE • SEOUL",
        blank=True,
    )
    title = models.CharField(
        max_length=200,
        default="Luminous Skin Crafted With Clinical Purity",
    )
    subtitle = models.TextField(
        default="Discover dermatologist-formulated skincare, makeup, hair rituals, and inner beauty collagen tailored to your unique complexion.",
        blank=True,
    )

    media_type = models.CharField(
        max_length=10,
        choices=MediaType.choices,
        default=MediaType.NONE,
    )
    background_image_url = models.URLField(max_length=500, blank=True)
    background_image_public_id = models.CharField(max_length=255, blank=True)
    background_video_url = models.URLField(max_length=500, blank=True)
    background_video_public_id = models.CharField(max_length=255, blank=True)
    video_poster_url = models.URLField(max_length=500, blank=True)

    overlay_opacity = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal("0.38"),
    )
    text_alignment = models.CharField(
        max_length=10,
        choices=Alignment.choices,
        default=Alignment.LEFT,
    )

    primary_cta_label = models.CharField(max_length=60, default="Explore Collection")
    primary_cta_url = models.CharField(max_length=255, default="/catalog.html")
    secondary_cta_label = models.CharField(
        max_length=60,
        default="Consult AI Beauty Advisor",
        blank=True,
    )
    secondary_cta_url = models.CharField(
        max_length=255,
        default="/ai-assistant.html",
        blank=True,
    )

    is_active = models.BooleanField(default=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = "cms_hero_content"
        constraints = [
            models.CheckConstraint(
                condition=Q(overlay_opacity__gte=Decimal("0.00"))
                & Q(overlay_opacity__lte=Decimal("0.95")),
                name="chk_hero_overlay_opacity_bounds",
            ),
        ]

    @classmethod
    def get_solo(cls) -> "HeroContent":
        obj, _ = cls.objects.get_or_create(singleton_key="primary")
        return obj


class WebsiteSettings(TimeStampedUUIDModel):
    """Global storefront, currency (KRW + ~UZS so'm), shipping, contact, and footer settings."""

    singleton_key = models.CharField(max_length=20, default="default", unique=True)
    brand_name = models.CharField(max_length=100, default="Solin Cosmetics")
    tagline = models.CharField(
        max_length=180,
        default="Conscious Korean Beauty & Clinical Formulations",
    )

    # Currency & Dual-Currency Display (KRW + ~ UZS Uzbek So'm)
    base_currency = models.CharField(max_length=3, default="KRW")
    secondary_display_currency = models.CharField(max_length=3, default="UZS")
    show_secondary_currency = models.BooleanField(default=True)
    krw_to_uzs_rate = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        default=Decimal("9.3000"),
    )
    krw_to_usd_rate = models.DecimalField(
        max_digits=12,
        decimal_places=6,
        default=Decimal("0.000720"),
    )

    # Shipping Rules (in Base Currency KRW)
    free_shipping_threshold = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("50000.00"),
    )
    standard_shipping_fee = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("3000.00"),
    )
    express_shipping_fee = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("6000.00"),
    )

    # Homepage Brand Story Excerpt
    about_home_title = models.CharField(
        max_length=160,
        default="The Philosophy of Quiet Radiance",
    )
    about_home_summary = models.TextField(
        default="Born in Seoul, Solin Cosmetics unites bio-fermented botanicals with dermatologist-tested active concentrations—delivering authentic, transparent formulations free from unnecessary irritants.",
    )
    about_home_image_url = models.URLField(max_length=500, blank=True)
    about_home_image_public_id = models.CharField(max_length=255, blank=True)

    # Contact & Business Details
    contact_email = models.EmailField(default="concierge@solincosmetics.com")
    support_phone = models.CharField(max_length=40, default="+82-2-555-0194")
    business_address = models.CharField(
        max_length=280,
        default="42 Dosan-daero, Gangnam-gu, Seoul, Republic of Korea",
    )
    business_hours = models.JSONField(
        default=dict,
        blank=True,
    )
    google_maps_embed_url = models.URLField(max_length=600, blank=True)

    # Social Media & Footer
    instagram_url = models.URLField(max_length=300, blank=True)
    kakao_channel_url = models.URLField(max_length=300, blank=True)
    telegram_url = models.URLField(max_length=300, blank=True)
    youtube_url = models.URLField(max_length=300, blank=True)
    tiktok_url = models.URLField(max_length=300, blank=True)

    footer_about_text = models.TextField(
        default="Authentic premium cosmetics, clinical skincare, and personalized AI beauty guidance.",
    )
    footer_copyright = models.CharField(
        max_length=180,
        default="© 2026 Solin Cosmetics. All rights reserved.",
    )

    class Meta:
        db_table = "cms_website_settings"

    @classmethod
    def get_solo(cls) -> "WebsiteSettings":
        obj, _ = cls.objects.get_or_create(
            singleton_key="default",
            defaults={
                "business_hours": {
                    "weekdays": "Mon – Fri: 09:30 – 18:30 KST",
                    "saturday": "Sat: 10:00 – 16:00 KST",
                    "sunday": "Sun & Public Holidays: Closed",
                }
            },
        )
        return obj


class PromotionalBanner(TimeStampedUUIDModel):
    """Admin-managed homepage promotional banners and seasonal spotlights."""

    title = models.CharField(max_length=160)
    subtitle = models.CharField(max_length=280, blank=True)
    badge_text = models.CharField(max_length=50, blank=True)
    image_url = models.URLField(max_length=500, blank=True)
    public_id = models.CharField(max_length=255, blank=True)
    cta_label = models.CharField(max_length=60, default="Shop Offer")
    cta_url = models.CharField(max_length=255, default="/catalog.html")
    display_order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "cms_promotional_banner"
        ordering = ["display_order", "-created_at"]


class AboutPageContent(TimeStampedUUIDModel):
    """Editable content sections for the About Us page."""

    singleton_key = models.CharField(max_length=20, default="default", unique=True)
    hero_headline = models.CharField(
        max_length=180,
        default="Crafted at the Intersection of Nature & Dermatology",
    )
    brand_story = models.TextField(
        default="Solin Cosmetics began with a singular conviction: luxury skincare should be judged by the integrity of its ingredients and the measurable harmony it brings to skin.",
    )
    brand_story_image_url = models.URLField(max_length=500, blank=True)
    brand_story_image_public_id = models.CharField(max_length=255, blank=True)
    company_introduction = models.TextField(
        default="Curating authentic Korean beauty innovations across face care, body rituals, artistry makeup, restorative hair care, and bio-available marine collagen.",
    )
    our_mission = models.TextField(
        default="To empower every individual with transparent, clinical-grade beauty solutions personalized through intelligent consultation.",
    )
    our_vision = models.TextField(
        default="To set the international benchmark for conscious, science-led beauty commerce bridging Seoul and global beauty communities.",
    )
    our_values = models.JSONField(default=list, blank=True)
    why_choose_us = models.JSONField(default=list, blank=True)
    quality_and_authenticity = models.TextField(
        default="100% direct brand sourcing, batch-verified expiration tracking, dermatologist-reviewed ingredient transparency, and cold-chain storage for sensitive actives.",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = "cms_about_page"

    @classmethod
    def get_solo(cls) -> "AboutPageContent":
        obj, _ = cls.objects.get_or_create(
            singleton_key="default",
            defaults={
                "our_values": [
                    {"title": "Ingredient Transparency", "description": "Full INCI disclosure and honest active concentrations."},
                    {"title": "Barrier-First Formulation", "description": "Gentle pH-balanced formulas tested for sensitive skin resilience."},
                    {"title": "Verified Authenticity", "description": "Guaranteed genuine products sourced directly from certified laboratories."},
                ],
                "why_choose_us": [
                    {"title": "AI-Guided Personalization", "description": "Data-backed matching for your exact skin type, hair profile, and ingredient goals."},
                    {"title": "Curated Clinical Efficacy", "description": "Every product is vetted for formulation stability and real customer results."},
                    {"title": "Seamless Cross-Border Pricing", "description": "Transparent KRW pricing with live UZS reference clarity and secure global payments."},
                ],
            },
        )
        return obj


class ContactMessage(TimeStampedUUIDModel):
    """Customer inquiry submitted through the Contact Us page."""

    class Status(models.TextChoices):
        NEW = "NEW", "New"
        IN_PROGRESS = "IN_PROGRESS", "In Progress"
        RESOLVED = "RESOLVED", "Resolved"
        ARCHIVED = "ARCHIVED", "Archived"

    name = models.CharField(max_length=120)
    email = models.EmailField()
    subject = models.CharField(max_length=200)
    message = models.TextField()
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="contact_messages",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.NEW,
        db_index=True,
    )
    admin_notes = models.TextField(blank=True)
    handled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="handled_inquiries",
    )
    resolved_at = models.DateTimeField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        db_table = "cms_contact_message"
        ordering = ["-created_at"]


class NewsletterSubscriber(TimeStampedUUIDModel):
    """Homepage & footer newsletter subscriber registry."""

    email = models.EmailField(unique=True, db_index=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "cms_newsletter_subscriber"
        ordering = ["-created_at"]
