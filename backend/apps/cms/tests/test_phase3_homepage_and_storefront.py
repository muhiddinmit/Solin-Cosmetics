"""
Phase 3 Automated Verification Suite:
- Dynamic Homepage CMS API (/api/v1/cms/homepage/) returning HeroContent (zero hardcoded media),
  WebsiteSettings (KRW + ~UZS rates), Featured Categories, Best Sellers, New Arrivals,
  Trending, Special Offers, Personalized Recommendations, and Approved Verified Reviews.
- Newsletter Subscription API (/api/v1/cms/newsletter/subscribe/) duplicate & validation handling.
- Live Search Suggestions API (/api/v1/catalog/search/suggestions/?q=...).
- Persistent Guest & Authenticated Cart Quick-Add (/api/v1/cart/items/) + Stock validation.
- Authenticated Wishlist Toggle (/api/v1/customer/wishlist/).
- Path-traversal-safe Static Frontend Gateway serving `/` (`frontend/index.html`) and CSS/JS assets.
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Product
from apps.cms.models import HeroContent, NewsletterSubscriber
from apps.reviews.models import Review


@pytest.mark.django_db
class TestPhase3HomepageAndStorefrontAPIs:
    def setup_method(self):
        self.client = APIClient()
        call_command("seed_sample_products")

    def test_homepage_payload_is_dynamic_and_hero_has_no_hardcoded_media(self):
        resp = self.client.get("/api/v1/cms/homepage/")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.data

        # Hero comes from DB with zero hardcoded media files by default
        assert data["hero"]["media_type"] == HeroContent.MediaType.NONE
        assert data["hero"]["background_image_url"] == ""
        assert data["hero"]["background_video_url"] == ""
        assert Decimal(data["hero"]["overlay_opacity"]) == Decimal("0.38")

        # Updating HeroContent in DB reflects immediately in API response
        hero = HeroContent.get_solo()
        hero.title = "Bespoke Seoul Skincare Rituals"
        hero.overlay_opacity = Decimal("0.52")
        hero.media_type = HeroContent.MediaType.VIDEO
        hero.background_video_url = "https://res.cloudinary.com/demo/video/upload/solin_hero.mp4"
        hero.save()

        updated_resp = self.client.get("/api/v1/cms/homepage/")
        assert updated_resp.data["hero"]["title"] == "Bespoke Seoul Skincare Rituals"
        assert updated_resp.data["hero"]["overlay_opacity"] == "0.52"
        assert updated_resp.data["hero"]["media_type"] == "VIDEO"

        # Currency settings include KRW + ~UZS rate
        assert data["settings"]["base_currency"] == "KRW"
        assert data["settings"]["secondary_display_currency"] == "UZS"

        # All 5 core categories & dynamic product sections populated from PostgreSQL
        assert len(data["featured_categories"]) == 5
        assert len(data["best_sellers"]) > 0
        assert len(data["new_arrivals"]) > 0
        assert len(data["trending_products"]) > 0
        assert len(data["special_offers"]) > 0
        assert all(item["has_discount"] is True for item in data["special_offers"])
        assert len(data["recommended_products"]) > 0

        # Only APPROVED reviews are exposed on Homepage
        unapproved_user = User.objects.create_user(
            email="pending@solin.com", password="Password!234"
        )
        first_prod = Product.objects.first()
        Review.objects.create(
            user=unapproved_user,
            product=first_prod,
            rating=2,
            title="Unapproved pending review",
            comment="Should not appear before admin approval",
            moderation_status=Review.ModerationStatus.PENDING,
        )
        after_rev_resp = self.client.get("/api/v1/cms/homepage/")
        titles = [r["title"] for r in after_rev_resp.data["customer_reviews"]]
        assert "Unapproved pending review" not in titles
        assert len(titles) >= 3

    def test_newsletter_subscription_and_live_search_suggestions(self):
        sub_resp = self.client.post(
            "/api/v1/cms/newsletter/subscribe/",
            {"email": "VIP.Member@Solin.com"},
            format="json",
        )
        assert sub_resp.status_code == status.HTTP_201_CREATED
        assert NewsletterSubscriber.objects.filter(email="vip.member@solin.com").exists()

        # Idempotent duplicate subscription returns 200 without crashing
        dup_resp = self.client.post(
            "/api/v1/cms/newsletter/subscribe/",
            {"email": "vip.member@solin.com"},
            format="json",
        )
        assert dup_resp.status_code == status.HTTP_200_OK
        assert dup_resp.data["created"] is False

        # Live search finds products by ingredient ("Centella") & category ("Collagen")
        search_resp = self.client.get("/api/v1/catalog/search/suggestions/?q=Centella")
        assert search_resp.status_code == status.HTTP_200_OK
        assert len(search_resp.data["products"]) >= 1

        collagen_resp = self.client.get("/api/v1/catalog/search/suggestions/?q=Collagen")
        assert collagen_resp.status_code == status.HTTP_200_OK
        assert len(collagen_resp.data["products"]) >= 1
        assert len(collagen_resp.data["categories"]) >= 1

    def test_guest_cart_quick_add_and_authenticated_wishlist_toggle(self):
        product = Product.objects.filter(is_active=True).first()

        # Guest adds product to cart
        add_resp = self.client.post(
            "/api/v1/cart/items/",
            {"product_id": str(product.id), "quantity": 2},
            format="json",
        )
        assert add_resp.status_code == status.HTTP_201_CREATED
        assert add_resp.data["cart"]["item_count"] == 2
        guest_token = add_resp.data["cart"]["guest_token"]

        # Subsequent guest GET retrieves persistent cart items
        cart_get = self.client.get(
            "/api/v1/cart/",
            HTTP_X_GUEST_CART_TOKEN=guest_token,
        )
        assert cart_get.status_code == status.HTTP_200_OK
        assert cart_get.data["cart"]["item_count"] == 2

        # Wishlist requires authentication and toggles cleanly
        assert (
            self.client.post(
                "/api/v1/customer/wishlist/",
                {"product_id": str(product.id)},
                format="json",
            ).status_code
            == status.HTTP_403_FORBIDDEN
        )

        customer = User.objects.create_user(
            email="wish@solin.com", password="StrongPassword!2026"
        )
        self.client.force_authenticate(user=customer)

        wish_add = self.client.post(
            "/api/v1/customer/wishlist/",
            {"product_id": str(product.id), "toggle": True},
            format="json",
        )
        assert wish_add.status_code == status.HTTP_200_OK
        assert wish_add.data["wishlisted"] is True
        assert wish_add.data["count"] == 1

        wish_remove = self.client.post(
            "/api/v1/customer/wishlist/",
            {"product_id": str(product.id), "toggle": True},
            format="json",
        )
        assert wish_remove.status_code == status.HTTP_200_OK
        assert wish_remove.data["wishlisted"] is False
        assert wish_remove.data["count"] == 0

    def test_frontend_gateway_serves_homepage_and_blocks_path_traversal(self):
        home_html = self.client.get("/")
        assert home_html.status_code == status.HTTP_200_OK
        body = b"".join(home_html.streaming_content).decode("utf-8")
        assert "Solin Cosmetics" in body
        assert "/js/pages/home.js" in body

        css_res = self.client.get("/css/tokens.css")
        assert css_res.status_code == status.HTTP_200_OK

        # Path traversal outside frontend/ must return 404
        traversal_res = self.client.get("/../.env")
        assert traversal_res.status_code == status.HTTP_404_NOT_FOUND
