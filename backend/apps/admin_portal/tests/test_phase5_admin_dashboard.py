"""
Phase 5 verification: standalone admin dashboard API.
- Dedicated admin auth (customers rejected, token isolation, revocation, deactivation)
- Role-based permissions (STAFF vs ADMIN vs SUPER_ADMIN)
- Product CRUD / stock / images / archive-on-delete
- Hero Studio (image + video upload, overlay, delete) reflected on public homepage
- Review moderation recalculates ratings
- Order status transitions, role-assignment rules, audit logging
- Storefront does not serve or link to the admin dashboard
"""
from __future__ import annotations

import io
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.admin_portal.models import AdminActivityLog, AdminSession
from apps.catalog.models import Brand, Category, Product
from apps.cms.models import HeroContent
from apps.orders.models import Order, OrderItem
from apps.reviews.models import Review

PWD = "StrongPassword!2026"


def png(name="x.png"):
    buf = io.BytesIO()
    Image.new("RGB", (40, 50), (200, 180, 160)).save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


def mp4(name="hero.mp4"):
    return SimpleUploadedFile(name, b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom", content_type="video/mp4")


def admin_client(email, role):
    User.objects.create_user(email=email, password=PWD, role=role, first_name="Op", last_name="Erator")
    c = APIClient()
    res = c.post("/api/v1/admin/auth/login/", {"email": email, "password": PWD}, format="json")
    assert res.status_code == 200, res.data
    c.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['admin_token']}")
    return c


@pytest.fixture(autouse=True)
def _reset_throttle_cache():
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    settings.CLOUDINARY_ENABLED = False


@pytest.mark.django_db
class TestAdminAuthIsolation:
    def test_login_is_rate_limited(self):
        c = APIClient()
        codes = [
            c.post("/api/v1/admin/auth/login/", {"email": "x@y.com", "password": "bad"}, format="json").status_code
            for _ in range(12)
        ]
        assert codes[0] == 401
        assert 429 in codes

    def test_customer_rejected_staff_allowed_and_logout_revokes(self):
        User.objects.create_user(email="cust@solin.com", password=PWD)
        c = APIClient()
        r = c.post("/api/v1/admin/auth/login/", {"email": "cust@solin.com", "password": PWD}, format="json")
        assert r.status_code == status.HTTP_403_FORBIDDEN
        assert "admin_token" not in r.data
        assert AdminSession.objects.count() == 0

        bad = c.post("/api/v1/admin/auth/login/", {"email": "cust@solin.com", "password": "nope"}, format="json")
        assert bad.status_code == status.HTTP_401_UNAUTHORIZED

        staff = admin_client("staff@solin.com", User.Role.STAFF)
        assert staff.get("/api/v1/admin/auth/me/").data["user"]["role"] == "STAFF"
        assert staff.get("/api/v1/admin/analytics/overview/").status_code == 200
        assert staff.post("/api/v1/admin/auth/logout/").status_code == 200
        assert staff.get("/api/v1/admin/auth/me/").status_code == status.HTTP_401_UNAUTHORIZED
        assert AdminActivityLog.objects.filter(action="ADMIN_LOGIN").exists()
        assert AdminActivityLog.objects.filter(action="ADMIN_LOGOUT").exists()

    def test_storefront_session_cookie_cannot_access_admin_api(self):
        user = User.objects.create_user(email="adm@solin.com", password=PWD, role=User.Role.ADMIN)
        c = APIClient()
        assert c.post("/api/v1/auth/login/", {"email": "adm@solin.com", "password": PWD}, format="json").status_code == 200
        # Valid storefront session for an admin user still must not authorize the admin API.
        assert c.get("/api/v1/admin/analytics/overview/").status_code in {401, 403}
        assert user.is_active

    def test_deactivated_admin_token_stops_working(self):
        c = admin_client("gone@solin.com", User.Role.ADMIN)
        User.objects.filter(email="gone@solin.com").update(is_active=False)
        assert c.get("/api/v1/admin/auth/me/").status_code == status.HTTP_401_UNAUTHORIZED

    def test_malformed_and_unknown_tokens_rejected(self):
        c = APIClient()
        c.credentials(HTTP_AUTHORIZATION="Bearer sln_adm_notreal")
        assert c.get("/api/v1/admin/auth/me/").status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestAdminRBAC:
    def test_staff_blocked_from_admin_only_areas_admin_allowed(self):
        staff = admin_client("s@solin.com", User.Role.STAFF)
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        forbidden = [
            ("get", "/api/v1/admin/customers/"),
            ("get", "/api/v1/admin/audit-logs/"),
            ("get", "/api/v1/admin/cms/hero/"),
            ("get", "/api/v1/admin/ai/settings/"),
            ("post", "/api/v1/admin/categories/"),
        ]
        for method, url in forbidden:
            assert getattr(staff, method)(url).status_code == 403, url
        for url in ["/api/v1/admin/customers/", "/api/v1/admin/audit-logs/", "/api/v1/admin/cms/hero/", "/api/v1/admin/ai/settings/"]:
            assert admin.get(url).status_code == 200, url
        assert staff.get("/api/v1/admin/products/").status_code == 200

    def test_role_assignment_only_by_super_admin_and_not_self(self):
        target = User.objects.create_user(email="t@solin.com", password=PWD)
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        assert admin.patch(f"/api/v1/admin/customers/{target.id}/", {"role": "STAFF"}, format="json").status_code == 403

        sup = admin_client("root@solin.com", User.Role.SUPER_ADMIN)
        ok = sup.patch(f"/api/v1/admin/customers/{target.id}/", {"role": "STAFF"}, format="json")
        assert ok.status_code == 200
        target.refresh_from_db()
        assert target.role == "STAFF" and target.is_staff

        me = User.objects.get(email="root@solin.com")
        assert sup.patch(f"/api/v1/admin/customers/{me.id}/", {"role": "CUSTOMER"}, format="json").status_code == 400
        assert sup.patch(f"/api/v1/admin/customers/{me.id}/", {"is_active": False}, format="json").status_code == 400

        # Admins also cannot edit privileged accounts
        assert admin.patch(f"/api/v1/admin/customers/{target.id}/", {"first_name": "X"}, format="json").status_code == 403

    def test_deactivating_account_revokes_its_admin_sessions(self):
        staff = admin_client("victim@solin.com", User.Role.STAFF)
        sup = admin_client("root@solin.com", User.Role.SUPER_ADMIN)
        victim = User.objects.get(email="victim@solin.com")
        assert sup.patch(f"/api/v1/admin/customers/{victim.id}/", {"is_active": False}, format="json").status_code == 200
        assert staff.get("/api/v1/admin/auth/me/").status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestAdminCatalogManagement:
    def test_product_crud_stock_images_and_archive(self, media):
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        brand = Brand.objects.create(name="Lab")
        cat = Category.objects.create(name="Serums")

        created = admin.post(
            "/api/v1/admin/products/",
            {
                "name": "Test Serum", "sku_prefix": "T-001", "brand": str(brand.id), "category": str(cat.id),
                "description": "d", "base_price": "30000", "discount_price": "25000", "initial_stock": 12,
                "suitable_skin_types": ["DRY"],
            },
            format="json",
        )
        assert created.status_code == 201, created.data
        pid = created.data["product"]["id"]
        assert created.data["product"]["total_available_stock"] == 12
        assert created.data["product"]["slug"] == "test-serum"

        # invalid discount rejected at DB/serializer level
        bad = admin.patch(f"/api/v1/admin/products/{pid}/", {"discount_price": "99999"}, format="json")
        assert bad.status_code >= 400

        upd = admin.patch(f"/api/v1/admin/products/{pid}/", {"base_price": "31000", "discount_price": "26000", "initial_stock": 7}, format="json")
        assert upd.status_code == 200
        assert upd.data["product"]["total_available_stock"] == 7

        up = admin.post(f"/api/v1/admin/products/{pid}/images/", {"images": [png("a.png"), png("b.png")]}, format="multipart")
        assert up.status_code == 201
        assert len(up.data["images"]) == 2
        assert sum(1 for i in up.data["images"] if i["is_primary"]) == 1
        svg = SimpleUploadedFile("x.svg", b"<svg/>", content_type="image/svg+xml")
        assert admin.post(f"/api/v1/admin/products/{pid}/images/", {"images": [svg]}, format="multipart").status_code == 400

        primary = next(i for i in up.data["images"] if i["is_primary"])
        after = admin.delete(f"/api/v1/admin/products/{pid}/images/{primary['id']}/")
        assert len(after.data["images"]) == 1 and after.data["images"][0]["is_primary"]

        # Public storefront sees it
        assert APIClient().get("/api/v1/catalog/products/test-serum/").status_code == 200

        # Variant stock cannot drop below reserved
        vid = created.data["product"]["variants"][0]["id"]
        from apps.catalog.models import Inventory
        Inventory.objects.filter(variant_id=vid).update(quantity_reserved=5)
        assert admin.patch(f"/api/v1/admin/variants/{vid}/", {"quantity_on_hand": 2}, format="json").status_code == 400
        Inventory.objects.filter(variant_id=vid).update(quantity_reserved=0)

        # Product with order history is archived, not destroyed
        product = Product.objects.get(pk=pid)
        user = User.objects.create_user(email="buyer@solin.com", password=PWD)
        order = Order.objects.create(user=user, subtotal_amount=1, grand_total=1, recipient_name="B", recipient_email="buyer@solin.com", recipient_phone="1")
        variant = product.variants.first()
        OrderItem.objects.create(order=order, product=product, variant=variant, product_name_snapshot="x", brand_name_snapshot="b", variant_name_snapshot="v", sku_snapshot="s", unit_price=1, effective_unit_price=1, quantity=1, line_total=1)
        arch = admin.delete(f"/api/v1/admin/products/{pid}/")
        assert arch.data["archived"] is True
        product.refresh_from_db()
        assert product.is_active is False
        assert APIClient().get("/api/v1/catalog/products/test-serum/").status_code == 404

        # Product without history is truly deleted
        c2 = admin.post("/api/v1/admin/products/", {"name": "Tmp", "sku_prefix": "T-002", "brand": str(brand.id), "category": str(cat.id), "description": "d", "base_price": "1000"}, format="json")
        assert admin.delete(f"/api/v1/admin/products/{c2.data['product']['id']}/").data["deleted"] is True

        assert AdminActivityLog.objects.filter(target_module="PRODUCTS").count() >= 5

    def test_category_admin_only_and_protected_delete(self):
        staff = admin_client("s@solin.com", User.Role.STAFF)
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        assert staff.post("/api/v1/admin/categories/", {"name": "N"}, format="json").status_code == 403
        r = admin.post("/api/v1/admin/categories/", {"name": "New Cat", "display_order": 1}, format="json")
        assert r.status_code == 201 and r.data["category"]["slug"] == "new-cat"
        cid = r.data["category"]["id"]
        brand = Brand.objects.create(name="B")
        Product.objects.create(sku_prefix="X1", name="P", brand=brand, category_id=cid, description="d", base_price=Decimal("1000"))
        assert admin.delete(f"/api/v1/admin/categories/{cid}/").status_code == 400


@pytest.mark.django_db
class TestHeroStudioAndModeration:
    def test_hero_media_lifecycle_reflected_on_public_homepage(self, media):
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        pub = APIClient()
        assert pub.get("/api/v1/cms/homepage/").data["hero"]["media_type"] == "NONE"

        assert admin.put("/api/v1/admin/cms/hero/", {"title": "New Headline", "overlay_opacity": "0.6", "primary_cta_label": "Go"}, format="json").status_code == 200
        assert admin.put("/api/v1/admin/cms/hero/", {"overlay_opacity": "1.5"}, format="json").status_code == 400

        up = admin.post("/api/v1/admin/cms/hero/media/", {"image": png("h.png")}, format="multipart")
        assert up.status_code == 201 and up.data["hero"]["media_type"] == "IMAGE"
        hero = pub.get("/api/v1/cms/homepage/").data["hero"]
        assert hero["title"] == "New Headline" and hero["overlay_opacity"] == "0.60"
        assert hero["background_image_url"]

        vid = admin.post("/api/v1/admin/cms/hero/media/", {"video": mp4()}, format="multipart")
        assert vid.data["hero"]["media_type"] == "VIDEO"
        fake = SimpleUploadedFile("f.mp4", b"not a video at all", content_type="video/mp4")
        assert admin.post("/api/v1/admin/cms/hero/media/", {"video": fake}, format="multipart").status_code == 400

        d1 = admin.delete("/api/v1/admin/cms/hero/media/?type=video")
        assert d1.data["hero"]["media_type"] == "IMAGE"  # falls back to remaining image
        d2 = admin.delete("/api/v1/admin/cms/hero/media/?type=image")
        assert d2.data["hero"]["media_type"] == "NONE"
        final = HeroContent.get_solo()
        assert final.background_image_url == "" and final.background_video_url == ""

    def test_review_moderation_recalculates_rating_and_visibility(self):
        call_command("seed_sample_products")
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        product = Product.objects.get(sku_prefix="SLN-FC-001")
        u = User.objects.create_user(email="rv@solin.com", password=PWD)
        rev = Review.objects.create(user=u, product=product, rating=1, title="Bad", comment="meh")
        assert rev.moderation_status == "PENDING"
        assert APIClient().get(f"/api/v1/catalog/products/{product.slug}/").data["reviews_summary"]["total_count"] == 1

        pending = admin.get("/api/v1/admin/reviews/?status=PENDING")
        assert pending.data["count"] == 1
        assert admin.post(f"/api/v1/admin/reviews/{rev.id}/moderate/", {"decision": "MAYBE"}, format="json").status_code == 400
        assert admin.post(f"/api/v1/admin/reviews/{rev.id}/moderate/", {"decision": "APPROVE"}, format="json").status_code == 200
        product.refresh_from_db()
        assert product.review_count == 2 and product.average_rating == Decimal("3.00")

        assert admin.post(f"/api/v1/admin/reviews/{rev.id}/moderate/", {"decision": "REJECT", "note": "spam"}, format="json").status_code == 200
        product.refresh_from_db()
        assert product.review_count == 1 and product.average_rating == Decimal("5.00")
        assert admin.delete(f"/api/v1/admin/reviews/{rev.id}/").status_code == 200


@pytest.mark.django_db
class TestOrdersAndSeparation:
    def _order(self, **kw):
        user = User.objects.create_user(email="o@solin.com", password=PWD)
        return Order.objects.create(user=user, subtotal_amount=1000, grand_total=1000, recipient_name="O", recipient_email="o@solin.com", recipient_phone="1", **kw)

    def test_order_status_transitions_are_enforced(self):
        admin = admin_client("a@solin.com", User.Role.STAFF)
        o = self._order(status=Order.Status.CONFIRMED, payment_status=Order.PaymentStatus.PAID)
        url = f"/api/v1/admin/orders/{o.order_number}/"
        assert admin.patch(url, {"status": "DELIVERED"}, format="json").status_code == 400
        assert admin.patch(url, {"status": "CANCELLED"}, format="json").status_code == 400  # paid → needs gateway refund
        ok = admin.patch(url, {"status": "PROCESSING", "note": "packing"}, format="json")
        assert ok.status_code == 200
        shipped = admin.patch(url, {"status": "SHIPPED", "tracking_carrier": "CJ", "tracking_number": "123"}, format="json")
        assert shipped.data["order"]["shipped_at"] and shipped.data["order"]["tracking_number"] == "123"
        assert len(shipped.data["order"]["status_history"]) == 2
        assert admin.patch(url, {"status": "PROCESSING"}, format="json").status_code == 400
        assert admin.get("/api/v1/admin/orders/?status=SHIPPED").data["count"] == 1

    def test_overview_metrics_and_storefront_separation(self):
        admin = admin_client("a@solin.com", User.Role.ADMIN)
        self._order(status=Order.Status.CONFIRMED, payment_status=Order.PaymentStatus.PAID)
        d = admin.get("/api/v1/admin/analytics/overview/").data
        assert d["kpis"]["total_orders"] == 1 and Decimal(d["kpis"]["gross_revenue"]) == Decimal("1000")
        assert len(d["revenue_series"]) == 14

        # Storefront gateway must not serve the admin app or reference it.
        c = APIClient()
        assert c.get("/admin-dashboard/index.html").status_code == 404
        assert c.get("/../admin-dashboard/login.html").status_code == 404
        nav = open("frontend/js/components/navbar.js", encoding="utf-8").read().lower()
        assert "admin" not in nav
