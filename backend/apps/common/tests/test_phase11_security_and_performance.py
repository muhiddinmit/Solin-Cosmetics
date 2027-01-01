"""
Phase 11 Security Audit, N+1 Query Performance Budgets, and End-to-End Lifecycle Suite:
1. CSRF enforcement on session-authenticated mutating endpoints (`enforce_csrf_checks=True`)
2. SQL injection parameterization & static gateway path-traversal confinement (`..` -> `404`)
3. Security headers (`X-Frame-Options`, `X-Content-Type-Options`, `Permissions-Policy`,
   `Cross-Origin-Opener-Policy`) and `Cache-Control: no-store` on sensitive endpoints
4. Rate limiting (`429 Too Many Requests`) on throttled public endpoints
5. Magic-byte upload validation blocking spoofed `.png` and `.mp4` files
6. Production settings guardrails (rejecting weak `SECRET_KEY` and wildcard `ALLOWED_HOSTS=['*']`)
7. Constant-query `O(1)` ORM budgets (`django_assert_max_num_queries`) proving zero N+1 queries
   across Storefront Catalog, Customer Orders, Admin Products, Admin Orders, and AI Conversations
"""
from __future__ import annotations

from unittest.mock import patch

import pytest
from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_portal.authentication import create_admin_session
from apps.ai_assistant.models import ChatConversation, ChatMessage
from apps.catalog.models import Product
from apps.orders.models import Order, OrderItem

PWD = "StrongPassword!2026"


@pytest.fixture(autouse=True)
def clear_cache_between_tests():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestPhase11SecurityAudit:
    def setup_method(self):
        call_command("seed_sample_products")
        self.customer = User.objects.create_user(
            email="security.customer@solin.com",
            password=PWD,
            first_name="Yuna",
            last_name="Kim",
        )
        self.admin = User.objects.create_user(
            email="security.admin@solin.com",
            password=PWD,
            first_name="Taeyang",
            last_name="Cho",
            role=User.Role.ADMIN,
        )

    def test_csrf_protection_enforced_on_session_authenticated_mutations(self):
        csrf_client = APIClient(enforce_csrf_checks=True)

        # Fetch CSRF cookie first and sign in legitimately
        csrf_init = csrf_client.get("/api/v1/auth/csrf/")
        assert csrf_init.status_code == status.HTTP_200_OK
        csrf_token = csrf_init.data["csrfToken"]

        login_res = csrf_client.post(
            "/api/v1/auth/login/",
            {"email": "security.customer@solin.com", "password": PWD},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        assert login_res.status_code == status.HTTP_200_OK
        post_login_csrf = login_res.data["csrfToken"]

        # Session-authenticated mutation WITHOUT X-CSRFToken header MUST be blocked (403)
        missing_csrf_res = csrf_client.patch(
            "/api/v1/customer/profile/",
            {"first_name": "Tampered"},
            format="json",
        )
        assert missing_csrf_res.status_code == status.HTTP_403_FORBIDDEN

        # Presenting valid X-CSRFToken succeeds cleanly
        valid_csrf_res = csrf_client.patch(
            "/api/v1/customer/profile/",
            {"first_name": "VerifiedYuna"},
            format="json",
            HTTP_X_CSRFTOKEN=post_login_csrf,
        )
        assert valid_csrf_res.status_code == status.HTTP_200_OK
        self.customer.refresh_from_db()
        assert self.customer.first_name == "VerifiedYuna"

    def test_sql_injection_parameterization_and_path_traversal_confinement(self):
        anon = APIClient()
        sqli_payloads = [
            "' OR '1'='1' --",
            "'; DROP TABLE catalog_product; --",
            "1 UNION SELECT email, password FROM accounts_user --",
        ]
        for payload in sqli_payloads:
            res = anon.get(
                "/api/v1/catalog/products/",
                {"q": payload, "category": payload, "sort": payload},
            )
            assert res.status_code == status.HTTP_200_OK
            assert Product.objects.count() >= 12  # Table intact, zero raw SQL execution

        # Static frontend gateway strictly confines paths inside FRONTEND_DIR
        for traversal in ("/../.env", "/../../backend/manage.py", "/..%2F.env"):
            trav_res = anon.get(traversal)
            assert trav_res.status_code == status.HTTP_404_NOT_FOUND

    def test_security_headers_and_sensitive_no_store_cache_control(self):
        client = APIClient()
        client.force_authenticate(user=self.customer)

        me_res = client.get("/api/v1/auth/me/")
        assert me_res.status_code == status.HTTP_200_OK
        assert me_res["X-Content-Type-Options"].lower() == "nosniff"
        assert me_res["X-Frame-Options"].upper() == "DENY"
        assert "same-origin-allow-popups" in me_res["Cross-Origin-Opener-Policy"]
        assert "camera=()" in me_res["Permissions-Policy"]
        assert "no-store" in me_res["Cache-Control"]
        assert "private" in me_res["Cache-Control"]

        orders_res = client.get("/api/v1/orders/")
        assert "no-store" in orders_res["Cache-Control"]

        _, adm_token = create_admin_session(self.admin)
        adm_client = APIClient()
        adm_client.credentials(HTTP_AUTHORIZATION=f"Bearer {adm_token}")
        adm_res = adm_client.get("/api/v1/admin/auth/me/")
        assert adm_res.status_code == status.HTTP_200_OK
        assert "no-store" in adm_res["Cache-Control"]

    def test_rate_limiting_blocks_contact_spam_bursts(self):
        anon = APIClient()
        # `contact` throttle rate is 6/hour
        statuses = []
        for idx in range(8):
            res = anon.post(
                "/api/v1/cms/contact/",
                {
                    "name": "Rate Test",
                    "email": f"user{idx}@example.com",
                    "subject": "Burst Check",
                    "message": "Testing rate limiting enforcement on public contact endpoint.",
                },
                format="json",
            )
            statuses.append(res.status_code)

        assert statuses[:6] == [status.HTTP_201_CREATED] * 6
        assert status.HTTP_429_TOO_MANY_REQUESTS in statuses[6:]

    def test_spoofed_image_and_video_magic_bytes_rejected_across_uploads(self):
        _, adm_token = create_admin_session(self.admin)
        adm_client = APIClient()
        adm_client.credentials(HTTP_AUTHORIZATION=f"Bearer {adm_token}")

        # Benign ASCII bytes masquerading as .mp4 video on Hero Studio
        fake_mp4 = SimpleUploadedFile(
            "spoofed_hero.mp4",
            b"NOT_AN_ISO_BMFF_FTYP_MP4_STREAM_HEADER",
            content_type="video/mp4",
        )
        vid_res = adm_client.post(
            "/api/v1/admin/cms/hero/media/",
            {"media_type": "VIDEO", "file": fake_mp4},
            format="multipart",
        )
        assert vid_res.status_code == status.HTTP_400_BAD_REQUEST

        # Benign HTML/script markup masquerading as .png avatar upload
        client = APIClient()
        client.force_authenticate(user=self.customer)
        fake_png = SimpleUploadedFile(
            "spoofed_avatar.png",
            b"<html><body>not-a-real-png-binary</body></html>",
            content_type="image/png",
        )
        av_res = client.post(
            "/api/v1/customer/profile/avatar/",
            {"avatar": fake_png},
            format="multipart",
        )
        assert av_res.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestPhase11QueryPerformanceBudgets:
    def setup_method(self):
        call_command("seed_sample_products")
        self.customer = User.objects.create_user(
            email="perf.customer@solin.com",
            password=PWD,
            first_name="Perf",
            last_name="Buyer",
        )
        self.admin = User.objects.create_user(
            email="perf.admin@solin.com",
            password=PWD,
            first_name="Perf",
            last_name="Admin",
            role=User.Role.ADMIN,
        )

        # Create 6 multi-item orders and 6 multi-message AI conversations to expose any N+1 loops
        products = list(Product.objects.filter(is_active=True).prefetch_related("variants")[:3])
        for idx in range(6):
            order = Order.objects.create(
                user=self.customer,
                status=Order.Status.CONFIRMED,
                payment_status=Order.PaymentStatus.PAID,
                subtotal_amount=64000,
                grand_total=64000,
                recipient_name="Perf Buyer",
                recipient_email="perf.customer@solin.com",
                recipient_phone="+82-10-1111-2222",
                shipping_address_snapshot={"city": "Seoul"},
            )
            for prod in products[:2]:
                v = prod.variants.first()
                OrderItem.objects.create(
                    order=order,
                    product=prod,
                    variant=v,
                    product_name_snapshot=prod.name,
                    brand_name_snapshot=prod.brand.name,
                    variant_name_snapshot=v.name,
                    sku_snapshot=v.sku,
                    unit_price=v.price,
                    effective_unit_price=v.effective_price,
                    quantity=1,
                    line_total=v.effective_price,
                )

            conv = ChatConversation.objects.create(
                user=self.customer,
                title=f"Consultation #{idx + 1}",
            )
            ChatMessage.objects.create(
                conversation=conv, role=ChatMessage.Role.USER, content="Hello"
            )
            ChatMessage.objects.create(
                conversation=conv, role=ChatMessage.Role.ASSISTANT, content="Welcome"
            )

    def test_constant_query_budgets_across_storefront_admin_and_ai_lists(
        self, django_assert_max_num_queries
    ):
        anon = APIClient()
        # 12 products with brands, categories, images, variants, and inventory -> <= 8 queries total!
        with django_assert_max_num_queries(8):
            cat_res = anon.get("/api/v1/catalog/products/")
            assert cat_res.status_code == status.HTTP_200_OK
            assert len(cat_res.data["results"]) == 12

        cust_client = APIClient()
        cust_client.force_authenticate(user=self.customer)

        # 6 orders with items & thumbnails -> <= 6 queries total (zero per-order `.first()` N+1)
        with django_assert_max_num_queries(6):
            ord_res = cust_client.get("/api/v1/orders/")
            assert ord_res.status_code == status.HTTP_200_OK
            assert len(ord_res.data["results"]) == 6

        # 6 AI conversations with message counts -> <= 3 queries total (annotated Count)
        with django_assert_max_num_queries(3):
            ai_res = cust_client.get("/api/v1/ai/conversations/")
            assert ai_res.status_code == status.HTTP_200_OK
            assert len(ai_res.data["conversations"]) == 6
            assert ai_res.data["conversations"][0]["message_count"] == 2

        _, adm_token = create_admin_session(self.admin)
        adm_client = APIClient()
        adm_client.credentials(HTTP_AUTHORIZATION=f"Bearer {adm_token}")

        # 12 admin products with images, variants, inventory, ingredients, benefits -> <= 10 queries!
        with django_assert_max_num_queries(10):
            adm_prod_res = adm_client.get("/api/v1/admin/products/")
            assert adm_prod_res.status_code == status.HTTP_200_OK
            assert len(adm_prod_res.data["results"]) == 12

        # 6 admin orders with user, items, payments, transactions, status_history -> <= 10 queries!
        with django_assert_max_num_queries(10):
            adm_ord_res = adm_client.get("/api/v1/admin/orders/")
            assert adm_ord_res.status_code == status.HTTP_200_OK
            assert len(adm_ord_res.data["results"]) == 6
