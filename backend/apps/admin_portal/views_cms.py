"""Admin CMS: Hero Studio (image/video upload, replace, delete, overlay), settings, banners, About."""
from __future__ import annotations

from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response

from apps.cms.models import AboutPageContent, HeroContent, PromotionalBanner, WebsiteSettings
from apps.common.permissions import IsAdminOrAbove
from apps.common.storage import MediaStorageService
from .models import AdminActivityLog
from .serializers import (
    AdminAboutPageSerializer,
    AdminHeroContentSerializer,
    AdminPromotionalBannerSerializer,
    AdminWebsiteSettingsSerializer,
)
from .services.audit_service import record_admin_action
from .views_auth import AdminBaseAPIView


class _AdminOnly(AdminBaseAPIView):
    permission_classes = [IsAdminOrAbove]


def _clear_hero_image(hero: HeroContent) -> None:
    if hero.background_image_public_id:
        MediaStorageService.delete_media(hero.background_image_public_id, resource_type="image")
    hero.background_image_url = ""
    hero.background_image_public_id = ""


def _clear_hero_video(hero: HeroContent) -> None:
    if hero.background_video_public_id:
        MediaStorageService.delete_media(hero.background_video_public_id, resource_type="video")
    hero.background_video_url = ""
    hero.background_video_public_id = ""


class AdminHeroView(_AdminOnly):
    def get(self, request):
        return Response({"hero": AdminHeroContentSerializer(HeroContent.get_solo()).data})

    @transaction.atomic
    def put(self, request):
        hero = HeroContent.get_solo()
        serializer = AdminHeroContentSerializer(hero, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        hero = serializer.save(updated_by=request.user)
        record_admin_action(
            request,
            action=AdminActivityLog.Action.CONFIG_CHANGE,
            target_module="HERO",
            target_id=str(hero.id),
            summary="Updated hero content.",
            changes_diff={k: str(v)[:120] for k, v in request.data.items()},
        )
        return Response({"success": True, "hero": AdminHeroContentSerializer(hero).data})


class AdminHeroMediaView(_AdminOnly):
    """POST uploads/replaces image or video (multipart `image` or `video`); DELETE removes media."""

    @transaction.atomic
    def post(self, request):
        hero = HeroContent.get_solo()
        if "video" in request.FILES:
            stored = MediaStorageService.upload_video(request.FILES["video"], folder="hero")
            _clear_hero_video(hero)
            hero.background_video_url = stored["url"]
            hero.background_video_public_id = stored["public_id"]
            hero.media_type = HeroContent.MediaType.VIDEO
            kind = "video"
        elif "image" in request.FILES:
            stored = MediaStorageService.upload_image(request.FILES["image"], folder="hero")
            _clear_hero_image(hero)
            hero.background_image_url = stored["url"]
            hero.background_image_public_id = stored["public_id"]
            hero.media_type = HeroContent.MediaType.IMAGE
            kind = "image"
        else:
            from rest_framework.exceptions import ValidationError

            raise ValidationError("Attach an `image` or `video` file.")
        if "video_poster" in request.FILES:
            poster = MediaStorageService.upload_image(request.FILES["video_poster"], folder="hero")
            hero.video_poster_url = poster["url"]
        hero.updated_by = request.user
        hero.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="HERO",
            target_id=str(hero.id),
            summary=f"Uploaded hero {kind}.",
        )
        return Response(
            {"success": True, "hero": AdminHeroContentSerializer(hero).data},
            status=status.HTTP_201_CREATED,
        )

    @transaction.atomic
    def delete(self, request):
        hero = HeroContent.get_solo()
        target = (request.query_params.get("type") or "all").lower()
        if target in {"image", "all"}:
            _clear_hero_image(hero)
        if target in {"video", "all"}:
            _clear_hero_video(hero)
            hero.video_poster_url = ""
        if hero.media_type == HeroContent.MediaType.VIDEO and not hero.background_video_url:
            hero.media_type = (
                HeroContent.MediaType.IMAGE
                if hero.background_image_url
                else HeroContent.MediaType.NONE
            )
        elif hero.media_type == HeroContent.MediaType.IMAGE and not hero.background_image_url:
            hero.media_type = (
                HeroContent.MediaType.VIDEO
                if hero.background_video_url
                else HeroContent.MediaType.NONE
            )
        hero.updated_by = request.user
        hero.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="HERO",
            target_id=str(hero.id),
            summary=f"Deleted hero media ({target}).",
        )
        return Response({"success": True, "hero": AdminHeroContentSerializer(hero).data})


class AdminWebsiteSettingsView(_AdminOnly):
    def get(self, request):
        return Response({"settings": AdminWebsiteSettingsSerializer(WebsiteSettings.get_solo()).data})

    @transaction.atomic
    def put(self, request):
        obj = WebsiteSettings.get_solo()
        serializer = AdminWebsiteSettingsSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.CONFIG_CHANGE,
            target_module="CMS",
            target_id=str(obj.id),
            summary="Updated website settings.",
            changes_diff={k: str(v)[:120] for k, v in request.data.items()},
        )
        return Response({"success": True, "settings": AdminWebsiteSettingsSerializer(obj).data})


class AdminAboutView(_AdminOnly):
    def get(self, request):
        return Response({"about": AdminAboutPageSerializer(AboutPageContent.get_solo()).data})

    @transaction.atomic
    def put(self, request):
        obj = AboutPageContent.get_solo()
        serializer = AdminAboutPageSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save(updated_by=request.user)
        record_admin_action(
            request,
            action=AdminActivityLog.Action.CONFIG_CHANGE,
            target_module="CMS",
            target_id=str(obj.id),
            summary="Updated About Us content.",
        )
        return Response({"success": True, "about": AdminAboutPageSerializer(obj).data})


class AdminBannerListCreateView(_AdminOnly):
    def get(self, request):
        qs = PromotionalBanner.objects.order_by("display_order", "-created_at")
        return Response({"banners": AdminPromotionalBannerSerializer(qs, many=True).data})

    def post(self, request):
        serializer = AdminPromotionalBannerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        banner = serializer.save()
        if "image" in request.FILES:
            stored = MediaStorageService.upload_image(request.FILES["image"], folder="banners")
            banner.image_url, banner.public_id = stored["url"], stored["public_id"]
            banner.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.CREATE,
            target_module="CMS",
            target_id=str(banner.id),
            summary=f"Created banner '{banner.title}'.",
        )
        return Response(
            {"success": True, "banner": AdminPromotionalBannerSerializer(banner).data},
            status=status.HTTP_201_CREATED,
        )


class AdminBannerDetailView(_AdminOnly):
    def patch(self, request, banner_id):
        banner = get_object_or_404(PromotionalBanner, pk=banner_id)
        serializer = AdminPromotionalBannerSerializer(banner, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        banner = serializer.save()
        if "image" in request.FILES:
            if banner.public_id:
                MediaStorageService.delete_media(banner.public_id)
            stored = MediaStorageService.upload_image(request.FILES["image"], folder="banners")
            banner.image_url, banner.public_id = stored["url"], stored["public_id"]
            banner.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="CMS",
            target_id=str(banner.id),
            summary=f"Updated banner '{banner.title}'.",
        )
        return Response({"success": True, "banner": AdminPromotionalBannerSerializer(banner).data})

    def delete(self, request, banner_id):
        banner = get_object_or_404(PromotionalBanner, pk=banner_id)
        title, pub = banner.title, banner.public_id
        banner.delete()
        if pub:
            MediaStorageService.delete_media(pub)
        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="CMS",
            target_id=str(banner_id),
            summary=f"Deleted banner '{title}'.",
        )
        return Response({"success": True, "deleted": True})
