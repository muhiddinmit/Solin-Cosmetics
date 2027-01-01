"""Public & CMS serializers for HeroContent, WebsiteSettings, Banners, and Newsletter."""
from __future__ import annotations

from rest_framework import serializers

from apps.ai_assistant.models import AIConfiguration
from .models import (
    AboutPageContent,
    ContactMessage,
    HeroContent,
    NewsletterSubscriber,
    PromotionalBanner,
    WebsiteSettings,
)


class HeroContentPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = HeroContent
        fields = [
            "eyebrow_text",
            "title",
            "subtitle",
            "media_type",
            "background_image_url",
            "background_video_url",
            "video_poster_url",
            "overlay_opacity",
            "text_alignment",
            "primary_cta_label",
            "primary_cta_url",
            "secondary_cta_label",
            "secondary_cta_url",
            "is_active",
            "updated_at",
        ]


class WebsiteSettingsPublicSerializer(serializers.ModelSerializer):
    ai_assistant_enabled = serializers.SerializerMethodField()

    class Meta:
        model = WebsiteSettings
        fields = [
            "brand_name",
            "tagline",
            "base_currency",
            "secondary_display_currency",
            "show_secondary_currency",
            "krw_to_uzs_rate",
            "free_shipping_threshold",
            "standard_shipping_fee",
            "express_shipping_fee",
            "about_home_title",
            "about_home_summary",
            "about_home_image_url",
            "contact_email",
            "support_phone",
            "business_address",
            "business_hours",
            "google_maps_embed_url",
            "instagram_url",
            "kakao_channel_url",
            "telegram_url",
            "youtube_url",
            "tiktok_url",
            "footer_about_text",
            "footer_copyright",
            "ai_assistant_enabled",
        ]

    def get_ai_assistant_enabled(self, obj: WebsiteSettings) -> bool:
        return AIConfiguration.get_solo().is_enabled


class PromotionalBannerPublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = PromotionalBanner
        fields = [
            "id",
            "title",
            "subtitle",
            "badge_text",
            "image_url",
            "cta_label",
            "cta_url",
            "display_order",
        ]


class AboutPagePublicSerializer(serializers.ModelSerializer):
    class Meta:
        model = AboutPageContent
        fields = [
            "hero_headline",
            "brand_story",
            "brand_story_image_url",
            "company_introduction",
            "our_mission",
            "our_vision",
            "our_values",
            "why_choose_us",
            "quality_and_authenticity",
            "updated_at",
        ]


class NewsletterSubscribeSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value: str) -> str:
        return value.strip().lower()

    def create(self, validated_data: dict) -> tuple[NewsletterSubscriber, bool]:
        subscriber, created = NewsletterSubscriber.objects.get_or_create(
            email=validated_data["email"],
            defaults={"is_active": True},
        )
        if not created and not subscriber.is_active:
            subscriber.is_active = True
            subscriber.save(update_fields=["is_active", "updated_at"])
            created = True
        return subscriber, created


class ContactMessageCreateSerializer(serializers.ModelSerializer):
    name = serializers.CharField(min_length=2, max_length=120, trim_whitespace=True)
    email = serializers.EmailField()
    subject = serializers.CharField(min_length=3, max_length=200, trim_whitespace=True)
    message = serializers.CharField(min_length=10, max_length=4000, trim_whitespace=True)

    class Meta:
        model = ContactMessage
        fields = ["name", "email", "subject", "message"]

    def validate_email(self, value: str) -> str:
        return value.strip().lower()
