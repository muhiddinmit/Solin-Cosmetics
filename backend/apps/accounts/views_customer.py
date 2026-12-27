"""
REST views for OAuth 2.0 (Google & Kakao) and the authenticated Customer Dashboard
(profile editing, beauty preferences, avatar upload, saved addresses, recently viewed,
and customer review history + eligible purchases).
"""
from __future__ import annotations

from django.db import transaction
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.selectors import optimize_product_cards_queryset
from apps.catalog.serializers import ProductCardSerializer
from apps.common.permissions import IsActiveAuthenticated
from apps.common.storage import MediaStorageService
from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review
from .models import Address
from .serializers import AddressSerializer, UserProfileSerializer, UserSerializer
from .services.oauth_service import (
    build_google_authorization_url,
    build_kakao_authorization_url,
    complete_google_oauth_callback,
    complete_kakao_oauth_callback,
    get_oauth_providers_status,
)


class OAuthProvidersStatusView(APIView):
    """Exposes whether Google and Kakao OAuth 2.0 client IDs are configured."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"providers": get_oauth_providers_status()})


class GoogleOAuthUrlView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "oauth"

    def get(self, request):
        next_path = request.query_params.get("next") or "/account.html"
        return Response(build_google_authorization_url(next_path))


class GoogleOAuthCallbackView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "oauth"

    def post(self, request):
        code = (request.data.get("code") or "").strip()
        state = (request.data.get("state") or "").strip()
        if not code:
            raise ValidationError({"code": "Missing Google authorization code."})
        user, next_path = complete_google_oauth_callback(request, code=code, state=state)
        return Response(
            {
                "success": True,
                "message": "Signed in with Google.",
                "user": UserSerializer(user).data,
                "next": next_path,
                "csrfToken": get_token(request),
            }
        )


class KakaoOAuthUrlView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "oauth"

    def get(self, request):
        next_path = request.query_params.get("next") or "/account.html"
        return Response(build_kakao_authorization_url(next_path))


class KakaoOAuthCallbackView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "oauth"

    def post(self, request):
        code = (request.data.get("code") or "").strip()
        state = (request.data.get("state") or "").strip()
        if not code:
            raise ValidationError({"code": "Missing Kakao authorization code."})
        user, next_path = complete_kakao_oauth_callback(request, code=code, state=state)
        return Response(
            {
                "success": True,
                "message": "Signed in with Kakao.",
                "user": UserSerializer(user).data,
                "next": next_path,
                "csrfToken": get_token(request),
            }
        )


class CustomerProfileView(APIView):
    """Retrieve or update personal details and beauty profile attributes."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        return Response({"user": UserSerializer(request.user).data})

    @transaction.atomic
    def patch(self, request):
        user = request.user
        data = request.data

        user_fields = []
        for field in ("first_name", "last_name", "phone_number"):
            if field in data:
                setattr(user, field, str(data[field] or "").strip())
                user_fields.append(field)
        if user_fields:
            user_fields.append("updated_at")
            user.save(update_fields=user_fields)

        profile = user.profile
        profile_payload = {
            k: data[k]
            for k in (
                "date_of_birth",
                "skin_type",
                "hair_type",
                "skin_concerns",
                "ingredient_allergies",
                "preferred_currency",
                "marketing_opt_in",
            )
            if k in data
        }
        if "date_of_birth" in profile_payload and profile_payload["date_of_birth"] == "":
            profile_payload["date_of_birth"] = None

        if profile_payload:
            serializer = UserProfileSerializer(profile, data=profile_payload, partial=True)
            serializer.is_valid(raise_exception=True)
            serializer.save()

        user.refresh_from_db()
        return Response(
            {
                "success": True,
                "message": "Your profile and beauty preferences have been saved.",
                "user": UserSerializer(user).data,
            }
        )


class CustomerAvatarView(APIView):
    """Uploads or removes the authenticated customer's profile photo."""

    permission_classes = [IsActiveAuthenticated]

    @transaction.atomic
    def post(self, request):
        avatar_file = request.FILES.get("avatar")
        if not avatar_file:
            raise ValidationError({"avatar": "Please attach an image file."})

        profile = request.user.profile
        old_pub_id = profile.avatar_public_id
        stored = MediaStorageService.upload_image(avatar_file, folder="avatars")
        profile.avatar_url = stored["url"]
        profile.avatar_public_id = stored["public_id"]
        profile.save(update_fields=["avatar_url", "avatar_public_id", "updated_at"])

        if old_pub_id:
            MediaStorageService.delete_media(old_pub_id, resource_type="image")

        return Response(
            {
                "success": True,
                "avatar_url": profile.avatar_url,
                "user": UserSerializer(request.user).data,
            }
        )

    @transaction.atomic
    def delete(self, request):
        profile = request.user.profile
        if profile.avatar_public_id:
            MediaStorageService.delete_media(profile.avatar_public_id, resource_type="image")
        profile.avatar_url = ""
        profile.avatar_public_id = ""
        profile.save(update_fields=["avatar_url", "avatar_public_id", "updated_at"])
        return Response({"success": True, "user": UserSerializer(request.user).data})


class CustomerAddressListCreateView(APIView):
    """Lists or adds saved addresses for the authenticated customer."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        addrs = request.user.addresses.all()
        return Response({"addresses": AddressSerializer(addrs, many=True).data})

    def post(self, request):
        serializer = AddressSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        # If first address for user, default to shipping default
        is_first = not request.user.addresses.exists()
        extra = {"user": request.user}
        if is_first and "is_default_shipping" not in request.data:
            extra["is_default_shipping"] = True
        addr = serializer.save(**extra)
        return Response(
            {
                "success": True,
                "address": AddressSerializer(addr).data,
                "addresses": AddressSerializer(request.user.addresses.all(), many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )


class CustomerAddressDetailView(APIView):
    """Edits or deletes an address owned by the authenticated customer."""

    permission_classes = [IsActiveAuthenticated]

    def patch(self, request, address_id):
        addr = get_object_or_404(Address, pk=address_id, user=request.user)
        serializer = AddressSerializer(addr, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        addr = serializer.save()
        return Response(
            {
                "success": True,
                "address": AddressSerializer(addr).data,
                "addresses": AddressSerializer(request.user.addresses.all(), many=True).data,
            }
        )

    def delete(self, request, address_id):
        addr = get_object_or_404(Address, pk=address_id, user=request.user)
        addr.delete()
        return Response(
            {
                "success": True,
                "addresses": AddressSerializer(request.user.addresses.all(), many=True).data,
            }
        )


class CustomerRecentlyViewedView(APIView):
    """Returns active products recently viewed by the authenticated customer."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        recent_entries = list(
            request.user.recently_viewed_products.filter(product__is_active=True)
            .order_by("-viewed_at")[:12]
        )
        ordered_ids = [r.product_id for r in recent_entries]
        products_by_id = {
            p.id: p
            for p in optimize_product_cards_queryset(
                request.user.recently_viewed_products.model._meta.get_field(
                    "product"
                ).remote_field.model.objects.filter(id__in=ordered_ids, is_active=True)
            )
        }
        ordered_products = [products_by_id[pid] for pid in ordered_ids if pid in products_by_id]
        return Response(
            {"products": ProductCardSerializer(ordered_products, many=True).data}
        )


class CustomerReviewsDashboardView(APIView):
    """Returns customer's submitted reviews plus eligible unreviewed purchased items."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        user_reviews = (
            Review.objects.filter(user=request.user)
            .select_related("product", "product__brand")
            .order_by("-created_at")
        )
        reviewed_product_ids = set(user_reviews.values_list("product_id", flat=True))

        eligible_items_qs = (
            OrderItem.objects.filter(
                order__user=request.user,
                order__status__in=[Order.Status.CONFIRMED, Order.Status.PROCESSING, Order.Status.SHIPPED, Order.Status.DELIVERED],
                product__is_active=True,
            )
            .exclude(product_id__in=reviewed_product_ids)
            .select_related("product", "order")
            .order_by("-created_at")
        )

        seen_products = set()
        eligible_to_review = []
        for item in eligible_items_qs:
            if item.product_id in seen_products:
                continue
            seen_products.add(item.product_id)
            eligible_to_review.append(
                {
                    "order_item_id": str(item.id),
                    "order_number": item.order.order_number,
                    "product_id": str(item.product_id),
                    "product_name": item.product_name_snapshot,
                    "product_slug": item.product.slug,
                    "brand_name": item.brand_name_snapshot,
                    "thumbnail_url": item.thumbnail_url_snapshot,
                }
            )

        return Response(
            {
                "reviews": [
                    {
                        "id": str(r.id),
                        "product_id": str(r.product_id),
                        "product_name": r.product.name,
                        "product_slug": r.product.slug,
                        "brand_name": r.product.brand.name,
                        "rating": r.rating,
                        "title": r.title,
                        "comment": r.comment,
                        "is_verified_purchase": r.is_verified_purchase,
                        "moderation_status": r.moderation_status,
                        "helpful_count": r.helpful_count,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in user_reviews
                ],
                "eligible_to_review": eligible_to_review,
            }
        )
