"""Public CMS views powering the dynamic Homepage, global navigation settings, and newsletter."""
from __future__ import annotations

from django.db.models import Count, F, Prefetch, Q
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.models import Category, Product
from apps.catalog.selectors import optimize_product_cards_queryset
from apps.catalog.serializers import CategoryTreeSerializer, ProductCardSerializer
from apps.reviews.models import Review
from apps.reviews.serializers import PublicReviewCardSerializer
from .models import AboutPageContent, HeroContent, PromotionalBanner, WebsiteSettings
from .serializers import (
    AboutPagePublicSerializer,
    ContactMessageCreateSerializer,
    HeroContentPublicSerializer,
    NewsletterSubscribeSerializer,
    PromotionalBannerPublicSerializer,
    WebsiteSettingsPublicSerializer,
)


def _get_category_tree_queryset():
    sub_qs = (
        Category.objects.filter(is_active=True)
        .annotate(
            product_count=Count(
                "products",
                filter=Q(products__is_active=True),
                distinct=True,
            )
        )
        .order_by("display_order", "name")
    )
    return (
        Category.objects.filter(parent__isnull=True, is_active=True)
        .annotate(
            product_count=Count(
                "products",
                filter=Q(products__is_active=True),
                distinct=True,
            )
            + Count(
                "subcategories__products",
                filter=Q(subcategories__products__is_active=True),
                distinct=True,
            )
        )
        .prefetch_related(Prefetch("subcategories", queryset=sub_qs, to_attr="active_subcategories"))
        .order_by("display_order", "name")
    )


def _build_recommended_products(request, base_qs) -> list[Product]:
    """
    Personalizes Homepage recommendations for authenticated users based on their
    saved skin_type / hair_type or recently viewed categories, falling back to
    featured & highest-rated formulations for new visitors.
    """
    user = getattr(request, "user", None)
    if user and user.is_authenticated:
        profile = getattr(user, "profile", None)
        personalized_ids: list = []

        if profile and (profile.skin_type or profile.hair_type):
            candidates = list(base_qs.order_by("-average_rating", "-total_sold")[:32])
            for prod in candidates:
                skin_match = profile.skin_type and profile.skin_type in (
                    prod.suitable_skin_types or []
                )
                hair_match = profile.hair_type and profile.hair_type in (
                    prod.suitable_hair_types or []
                )
                if skin_match or hair_match:
                    personalized_ids.append(prod.id)
                if len(personalized_ids) >= 8:
                    break

        if len(personalized_ids) < 8:
            recent_cat_ids = list(
                user.recently_viewed_products.values_list("product__category_id", flat=True)[:5]
            )
            if recent_cat_ids:
                extra = list(
                    base_qs.filter(category_id__in=recent_cat_ids)
                    .exclude(id__in=personalized_ids)
                    .order_by("-average_rating", "-total_sold")
                    .values_list("id", flat=True)[: 8 - len(personalized_ids)]
                )
                personalized_ids.extend(extra)

        if personalized_ids:
            matched = list(base_qs.filter(id__in=personalized_ids))
            if len(matched) < 8:
                fillers = list(
                    base_qs.exclude(id__in=[m.id for m in matched]).order_by(
                        "-is_featured", "-average_rating", "-total_sold"
                    )[: 8 - len(matched)]
                )
                matched.extend(fillers)
            return matched[:8]

    return list(
        base_qs.order_by("-is_featured", "-average_rating", "-review_count", "-created_at")[:8]
    )


class PublicSettingsView(APIView):
    """Global header/footer settings and navigation category hierarchy."""

    permission_classes = [AllowAny]

    def get(self, request):
        settings_obj = WebsiteSettings.get_solo()
        categories = _get_category_tree_queryset()
        wishlist_ids: list[str] = []
        if request.user and request.user.is_authenticated:
            wishlist_ids = [
                str(pid)
                for pid in request.user.wishlist_items.values_list("product_id", flat=True)
            ]

        return Response(
            {
                "settings": WebsiteSettingsPublicSerializer(settings_obj).data,
                "categories": CategoryTreeSerializer(categories, many=True).data,
                "wishlist_product_ids": wishlist_ids,
            }
        )


class HomepagePayloadView(APIView):
    """
    Consolidated database-driven payload for all 11 Homepage sections.
    Never returns hardcoded hero media or static placeholder products.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        now = timezone.now()
        hero = HeroContent.get_solo()
        settings_obj = WebsiteSettings.get_solo()

        banners_qs = PromotionalBanner.objects.filter(is_active=True).filter(
            Q(starts_at__isnull=True) | Q(starts_at__lte=now),
            Q(ends_at__isnull=True) | Q(ends_at__gte=now),
        )[:4]

        featured_categories = _get_category_tree_queryset()
        base_products = optimize_product_cards_queryset(Product.objects.filter(is_active=True))

        best_sellers = list(
            base_products.order_by("-total_sold", "-average_rating", "-created_at")[:8]
        )
        new_arrivals = list(base_products.order_by("-created_at")[:8])
        trending_products = list(
            base_products.order_by("-is_trending", "-view_count", "-total_sold", "-created_at")[:8]
        )
        special_offers = list(
            base_products.filter(
                discount_price__isnull=False,
                discount_price__lt=F("base_price"),
            ).order_by("-is_featured", "-total_sold", "-created_at")[:8]
        )
        recommended_products = _build_recommended_products(request, base_products)

        reviews_qs = (
            Review.objects.filter(
                moderation_status=Review.ModerationStatus.APPROVED,
                product__is_active=True,
            )
            .select_related("user", "product", "product__brand")
            .prefetch_related("images")
            .order_by("-is_verified_purchase", "-rating", "-helpful_count", "-created_at")[:6]
        )

        return Response(
            {
                "hero": HeroContentPublicSerializer(hero).data,
                "settings": WebsiteSettingsPublicSerializer(settings_obj).data,
                "promotional_banners": PromotionalBannerPublicSerializer(
                    banners_qs, many=True
                ).data,
                "featured_categories": CategoryTreeSerializer(
                    featured_categories, many=True
                ).data,
                "best_sellers": ProductCardSerializer(best_sellers, many=True).data,
                "new_arrivals": ProductCardSerializer(new_arrivals, many=True).data,
                "trending_products": ProductCardSerializer(trending_products, many=True).data,
                "special_offers": ProductCardSerializer(special_offers, many=True).data,
                "recommended_products": ProductCardSerializer(
                    recommended_products, many=True
                ).data,
                "customer_reviews": PublicReviewCardSerializer(reviews_qs, many=True).data,
            }
        )


class AboutPagePublicView(APIView):
    """Dynamic About Us page content."""

    permission_classes = [AllowAny]

    def get(self, request):
        about = AboutPageContent.get_solo()
        return Response({"about": AboutPagePublicSerializer(about).data})


class NewsletterSubscribeView(APIView):
    """Subscribes a visitor's email address to the Solin Cosmetics newsletter."""

    permission_classes = [AllowAny]
    throttle_scope = "newsletter"

    def post(self, request):
        serializer = NewsletterSubscribeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        subscriber, created = serializer.save()
        msg = (
            "Thank you for subscribing to Solin Cosmetics private dispatches."
            if created
            else "You are already subscribed to Solin Cosmetics updates."
        )
        return Response(
            {
                "success": True,
                "created": created,
                "email": subscriber.email,
                "message": msg,
            },
            status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
        )


class ContactInquiryCreateView(APIView):
    """Persists customer Contact Us inquiries to PostgreSQL for admin management."""

    permission_classes = [AllowAny]
    throttle_scope = "contact"

    def post(self, request):
        serializer = ContactMessageCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        ip = forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR")
        actor = request.user if (request.user and request.user.is_authenticated) else None

        inquiry = serializer.save(
            user=actor,
            ip_address=ip or None,
        )
        return Response(
            {
                "success": True,
                "inquiry_id": str(inquiry.id),
                "message": "Thank you for contacting Solin Cosmetics. Our concierge team has received your inquiry.",
            },
            status=status.HTTP_201_CREATED,
        )
