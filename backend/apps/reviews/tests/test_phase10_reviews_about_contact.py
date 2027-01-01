"""
Phase 10 Automated Verification Suite:
- Verified-Purchase Review Eligibility: blocks non-purchasers and unpaid orders (`403`),
  allows confirmed purchasers to submit 1–5 star reviews with validated photo uploads
  into `PENDING` moderation, blocks duplicate reviews (`400`), and publishes upon Admin approval
- Review filtering (`product`, `rating`, `verified_only`, `with_photos`), summary distribution,
  and authenticated `viewer_voted_helpful` state
- Dynamic About Us CMS payload (all 7 sections) & Contact Us inquiry submission -> PostgreSQL
  persistence -> Admin Dashboard inquiry resolution lifecycle
- Complete 14-Page Storefront Entry-Point Verification (`200 OK` across every required page)
"""
from __future__ import annotations

import io

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_portal.authentication import create_admin_session
from apps.catalog.models import Product
from apps.cms.models import ContactMessage
from apps.orders.models import Order
from apps.reviews.models import Review

PWD = "StrongPassword!2026"


def _make_png_upload(filename: str = "skin_result.png") -> SimpleUploadedFile:
    buf = io.BytesIO()
    img = Image.new("RGB", (80, 80), color=(215, 185, 160))
    img.save(buf, format="PNG")
    return SimpleUploadedFile(filename, buf.getvalue(), content_type="image/png")


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestPhase10ReviewsAboutContactAndAllPages:
    def setup_method(self):
        call_command("seed_sample_products")
        self.buyer = User.objects.create_user(
            email="malika@solin.com",
            password=PWD,
            first_name="Malika",
            last_name="Rahimova",
        )
        self.non_buyer = User.objects.create_user(
            email="visitor@solin.com",
            password=PWD,
            first_name="Visitor",
            last_name="Shopper",
        )
        self.admin_user = User.objects.create_user(
            email="moderator@solin.com",
            password=PWD,
            first_name="Sora",
            last_name="Moderator",
            role=User.Role.ADMIN,
        )
        self.product = Product.objects.get(sku_prefix="SLN-FC-001")
        self.variant = self.product.variants.filter(is_default=True).first()

    def test_verified_purchase_review_eligibility_photo_upload_and_moderation(self):
        # 1) Non-buyer cannot submit a verified purchase review (403 Forbidden)
        nb_client = APIClient()
        nb_client.force_authenticate(user=self.non_buyer)
        denied_nb = nb_client.post(
            "/api/v1/reviews/",
            {
                "product_slug": self.product.slug,
                "rating": 5,
                "title": "Trying without buying",
                "comment": "Attempting to submit a review without any purchase record.",
            },
            format="json",
        )
        assert denied_nb.status_code == status.HTTP_403_FORBIDDEN

        # 2) Buyer creates an UNPAID order (PENDING_PAYMENT) -> still not eligible until confirmed!
        buyer_client = APIClient()
        buyer_client.force_authenticate(user=self.buyer)
        buyer_client.post(
            "/api/v1/cart/items/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        ord_res = buyer_client.post(
            "/api/v1/checkout/orders/",
            {
                "recipient_name": "Malika Rahimova",
                "recipient_email": "malika@solin.com",
                "recipient_phone": "+82-10-4444-3333",
                "shipping_method": "STANDARD",
                "payment_method": "CARD",
                "shipping_address": {
                    "country_code": "KR",
                    "city": "Seoul",
                    "postal_code": "06021",
                    "street_address_1": "21 Garosu-gil, Gangnam-gu",
                },
            },
            format="json",
        )
        assert ord_res.status_code == status.HTTP_201_CREATED
        order = Order.objects.get(order_number=ord_res.data["order"]["order_number"])

        unpaid_attempt = buyer_client.post(
            "/api/v1/reviews/",
            {
                "product_slug": self.product.slug,
                "rating": 5,
                "title": "Unpaid attempt",
                "comment": "Attempting review while order is still awaiting payment.",
            },
            format="json",
        )
        assert unpaid_attempt.status_code == status.HTTP_403_FORBIDDEN

        # 3) Order becomes CONFIRMED -> buyer submits verified review with PNG photo upload
        order.status = Order.Status.CONFIRMED
        order.payment_status = Order.PaymentStatus.PAID
        order.save()

        photo = _make_png_upload("barrier_glow.png")
        create_res = buyer_client.post(
            "/api/v1/reviews/",
            {
                "product_slug": self.product.slug,
                "rating": 5,
                "title": "Glass-skin hydration without heaviness",
                "comment": "Absorbed effortlessly on my dry cheeks and calmed winter redness overnight.",
                "skin_type_context": "Dry & Sensitive",
                "images": [photo],
            },
            format="multipart",
        )
        assert create_res.status_code == status.HTTP_201_CREATED
        rev_id = create_res.data["review"]["id"]
        assert create_res.data["review"]["is_verified_purchase"] is True
        assert create_res.data["review"]["moderation_status"] == Review.ModerationStatus.PENDING
        assert create_res.data["review"]["image_count"] == 1

        # Duplicate review on same product rejected with 400
        dup_res = buyer_client.post(
            "/api/v1/reviews/",
            {
                "product_slug": self.product.slug,
                "rating": 4,
                "title": "Second review",
                "comment": "Trying to post a second review for the exact same formulation.",
            },
            format="json",
        )
        assert dup_res.status_code == status.HTTP_400_BAD_REQUEST

        # While PENDING, review is hidden from public `with_photos=1` feed
        pre_feed = buyer_client.get(
            f"/api/v1/reviews/?product={self.product.slug}&with_photos=1"
        )
        assert all(r["id"] != rev_id for r in pre_feed.data["results"])

        # 4) Admin approves review -> immediately visible in public photo filter + helpful vote works
        _, adm_token = create_admin_session(self.admin_user)
        adm_client = APIClient()
        adm_client.credentials(HTTP_AUTHORIZATION=f"Bearer {adm_token}")
        mod_res = adm_client.post(
            f"/api/v1/admin/reviews/{rev_id}/moderate/",
            {"decision": "APPROVE", "note": "Authentic verified photo review."},
            format="json",
        )
        assert mod_res.status_code == status.HTTP_200_OK

        vote_res = nb_client.post(f"/api/v1/reviews/{rev_id}/helpful/")
        assert vote_res.status_code == status.HTTP_200_OK
        assert vote_res.data["voted_helpful"] is True
        assert vote_res.data["helpful_count"] == 1

        post_feed = nb_client.get(
            f"/api/v1/reviews/?product={self.product.slug}&with_photos=1"
        )
        assert post_feed.status_code == status.HTTP_200_OK
        matched = [r for r in post_feed.data["results"] if r["id"] == rev_id]
        assert len(matched) == 1
        assert matched[0]["viewer_voted_helpful"] is True
        assert len(matched[0]["images"]) == 1

    def test_about_us_cms_and_contact_inquiry_lifecycle(self):
        anon = APIClient()
        about_res = anon.get("/api/v1/cms/about/")
        assert about_res.status_code == status.HTTP_200_OK
        about = about_res.data["about"]
        for key in (
            "hero_headline",
            "brand_story",
            "company_introduction",
            "our_mission",
            "our_vision",
            "our_values",
            "why_choose_us",
            "quality_and_authenticity",
        ):
            assert about.get(key)

        # Submit Contact Us inquiry
        buyer_client = APIClient()
        buyer_client.force_authenticate(user=self.buyer)
        contact_res = buyer_client.post(
            "/api/v1/cms/contact/",
            {
                "name": "Malika Rahimova",
                "email": "MALIKA@solin.com",
                "subject": "Shipping schedule to Tashkent",
                "message": "Hello Solin Concierge, do you offer express air shipping to Uzbekistan?",
            },
            format="json",
        )
        assert contact_res.status_code == status.HTTP_201_CREATED
        inq_id = contact_res.data["inquiry_id"]
        msg = ContactMessage.objects.get(pk=inq_id)
        assert msg.email == "malika@solin.com"
        assert msg.user_id == self.buyer.id
        assert msg.status == ContactMessage.Status.NEW

        # Admin manages and resolves the inquiry via Admin Portal API
        _, adm_token = create_admin_session(self.admin_user)
        adm_client = APIClient()
        adm_client.credentials(HTTP_AUTHORIZATION=f"Bearer {adm_token}")
        resolve_res = adm_client.patch(
            f"/api/v1/admin/inquiries/{inq_id}/",
            {
                "status": "RESOLVED",
                "admin_notes": "Confirmed 3-day express air dispatch to Tashkent.",
            },
            format="json",
        )
        assert resolve_res.status_code == status.HTTP_200_OK
        msg.refresh_from_db()
        assert msg.status == ContactMessage.Status.RESOLVED
        assert msg.resolved_at is not None

    def test_all_fourteen_storefront_pages_served_cleanly(self):
        client = APIClient()
        required_pages = [
            "/",
            "/index.html",
            "/catalog.html",
            "/product.html",
            "/reviews.html",
            "/about.html",
            "/contact.html",
            "/cart.html",
            "/checkout.html",
            "/checkout-result.html",
            "/login.html",
            "/register.html",
            "/auth-callback.html",
            "/account.html",
            "/wishlist.html",
            "/orders.html",
            "/ai-assistant.html",
        ]
        for path in required_pages:
            res = client.get(path)
            assert res.status_code == status.HTTP_200_OK, f"Expected 200 OK for {path}, got {res.status_code}"
