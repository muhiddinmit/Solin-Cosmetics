"""
Comprehensive Phase 2 automated test suite:
- Database schema constraints (UUIDs, Decimals, CheckConstraints, UniqueConstraints)
- Currency defaults (KRW + ~UZS Uzbek So'm) & HeroContent zero-hardcoding guarantee
- Registration, Login (Remember Me), Logout, /me, Guest Cart Merge
- Email Verification (single-use SHA-256 token)
- Forgot Password, Reset Password, Change Password
- 4-Tier RBAC enforcement (CUSTOMER blocked from admin endpoints; STAFF/ADMIN/SUPER_ADMIN matrix)
- Secure media upload validators & local fallback storage
"""
from __future__ import annotations

import io
import re
import uuid
from decimal import Decimal

import pytest
from PIL import Image
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from apps.accounts.models import Address, User
from apps.cart.models import Cart, CartItem
from apps.catalog.models import Brand, Category, Inventory, Product, ProductVariant
from apps.cms.models import HeroContent, WebsiteSettings
from apps.common.storage import MediaStorageService
from apps.common.validators import validate_uploaded_image, validate_uploaded_video
from apps.payments.models import Payment, PaymentWebhookEvent
from apps.reviews.models import Review


@pytest.mark.django_db
class TestDatabaseSchemaAndConstraints:
    def test_hero_and_website_settings_defaults_have_no_hardcoded_media(self):
        hero = HeroContent.get_solo()
        assert hero.media_type == HeroContent.MediaType.NONE
        assert hero.background_image_url == ""
        assert hero.background_video_url == ""

        settings_obj = WebsiteSettings.get_solo()
        assert settings_obj.base_currency == "KRW"
        assert settings_obj.secondary_display_currency == "UZS"
        assert settings_obj.show_secondary_currency is True
        assert settings_obj.krw_to_uzs_rate > Decimal("0")

        hero.overlay_opacity = Decimal("1.20")
        with pytest.raises(IntegrityError), transaction.atomic():
            hero.save()

    def test_catalog_inventory_and_review_constraints(self):
        brand = Brand.objects.create(name="Solin Lab")
        category = Category.objects.create(name="Face Care Test")

        category.parent = category
        with pytest.raises(IntegrityError), transaction.atomic():
            category.save()
        category.parent = None

        with pytest.raises(IntegrityError), transaction.atomic():
            Product.objects.create(
                sku_prefix="SLN-BAD",
                name="Invalid Discount Cream",
                brand=brand,
                category=category,
                description="Test",
                base_price=Decimal("35000.00"),
                discount_price=Decimal("40000.00"),
            )

        product = Product.objects.create(
            sku_prefix="SLN-001",
            name="Centella Barrier Cream",
            brand=brand,
            category=category,
            description="Hydrating barrier cream.",
            base_price=Decimal("38000.00"),
            discount_price=Decimal("32000.00"),
        )
        assert product.effective_price == Decimal("32000.00")
        assert product.has_discount is True

        variant = ProductVariant.objects.create(
            product=product,
            sku="SLN-001-50ML",
            name="50ml",
            price=Decimal("38000.00"),
            discount_price=Decimal("32000.00"),
            is_default=True,
        )
        inventory = Inventory.objects.create(
            variant=variant,
            quantity_on_hand=10,
            quantity_reserved=3,
        )
        assert inventory.available_quantity == 7

        inventory.quantity_reserved = 15
        with pytest.raises(IntegrityError), transaction.atomic():
            inventory.save()

        user = User.objects.create_user(email="reviewer@example.com", password="StrongPassword!23")
        with pytest.raises(IntegrityError), transaction.atomic():
            Review.objects.create(
                product=product,
                user=user,
                rating=6,
                title="Invalid Rating",
                comment="Should fail check constraint",
            )

    def test_address_default_exclusivity_and_webhook_idempotency(self):
        user = User.objects.create_user(email="addr@example.com", password="StrongPassword!23")
        addr1 = Address.objects.create(
            user=user,
            label="Home",
            recipient_name="Mina Kim",
            phone_number="+821012345678",
            postal_code="06021",
            city="Seoul",
            street_address_1="Dosan-daero 42",
            is_default_shipping=True,
        )
        addr2 = Address.objects.create(
            user=user,
            label="Office",
            recipient_name="Mina Kim",
            phone_number="+821012345678",
            postal_code="06134",
            city="Seoul",
            street_address_1="Teheran-ro 152",
            is_default_shipping=True,
        )
        addr1.refresh_from_db()
        assert addr1.is_default_shipping is False
        assert addr2.is_default_shipping is True

        PaymentWebhookEvent.objects.create(
            provider=Payment.Provider.STRIPE,
            external_event_id="evt_test_12345",
            event_type="payment_intent.succeeded",
        )
        with pytest.raises(IntegrityError), transaction.atomic():
            PaymentWebhookEvent.objects.create(
                provider=Payment.Provider.STRIPE,
                external_event_id="evt_test_12345",
                event_type="payment_intent.succeeded",
            )


@pytest.mark.django_db
class TestAuthenticationAndAccountSecurityAPI:
    def setup_method(self):
        self.client = APIClient()

    def test_register_prevents_role_escalation_sends_verification_and_merges_guest_cart(self):
        brand = Brand.objects.create(name="Solin Botanicals")
        cat = Category.objects.create(name="Serums Test")
        product = Product.objects.create(
            sku_prefix="SLN-101",
            name="Hyaluronic Ampoule",
            brand=brand,
            category=cat,
            description="Deep hydration.",
            base_price=Decimal("42000.00"),
        )
        variant = ProductVariant.objects.create(
            product=product,
            sku="SLN-101-30ML",
            name="30ml",
            price=Decimal("42000.00"),
            is_default=True,
        )
        Inventory.objects.create(variant=variant, quantity_on_hand=20)
        guest_token = uuid.uuid4()
        guest_cart = Cart.objects.create(guest_token=guest_token)
        CartItem.objects.create(cart=guest_cart, variant=variant, quantity=2)

        resp = self.client.post(
            "/api/v1/auth/register/",
            {
                "email": "Customer.One@Example.com",
                "first_name": "Seojin",
                "last_name": "Park",
                "password": "LuxuryBeautyPassword!2026",
                "password_confirm": "LuxuryBeautyPassword!2026",
                "role": "SUPER_ADMIN",
                "marketing_opt_in": True,
            },
            format="json",
            HTTP_X_GUEST_CART_TOKEN=str(guest_token),
        )
        assert resp.status_code == status.HTTP_201_CREATED
        user_data = resp.data["user"]
        assert user_data["email"] == "customer.one@example.com"
        assert user_data["role"] == User.Role.CUSTOMER
        assert user_data["is_email_verified"] is False
        assert user_data["profile"]["marketing_opt_in"] is True

        user = User.objects.get(email="customer.one@example.com")
        assert user.cart.items.count() == 1
        assert user.cart.items.first().quantity == 2
        assert not Cart.objects.filter(guest_token=guest_token).exists()

        assert len(mail.outbox) == 1
        match = re.search(r"token=([A-Za-z0-9_\-]+)", mail.outbox[0].body)
        assert match is not None
        raw_token = match.group(1)

        verify_resp = self.client.post(
            "/api/v1/auth/email/verify/",
            {"token": raw_token},
            format="json",
        )
        assert verify_resp.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.is_email_verified is True

        replay_resp = self.client.post(
            "/api/v1/auth/email/verify/",
            {"token": raw_token},
            format="json",
        )
        assert replay_resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_login_remember_me_logout_and_password_reset_flow(self):
        user = User.objects.create_user(
            email="shopper@solin.com",
            password="InitialPassword!2026",
            first_name="Aziza",
            last_name="Karimova",
        )

        bad_login = self.client.post(
            "/api/v1/auth/login/",
            {"email": "shopper@solin.com", "password": "WrongPassword!111"},
            format="json",
        )
        assert bad_login.status_code in {status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN}

        ok_login = self.client.post(
            "/api/v1/auth/login/",
            {
                "email": "SHOPPER@solin.com",
                "password": "InitialPassword!2026",
                "remember_me": False,
            },
            format="json",
        )
        assert ok_login.status_code == status.HTTP_200_OK
        assert self.client.session.get_expire_at_browser_close() is True

        me_resp = self.client.get("/api/v1/auth/me/")
        assert me_resp.status_code == status.HTTP_200_OK
        assert me_resp.data["user"]["email"] == "shopper@solin.com"

        chg_resp = self.client.post(
            "/api/v1/auth/password/change/",
            {
                "current_password": "InitialPassword!2026",
                "new_password": "UpdatedSecurePassword!2026",
                "new_password_confirm": "UpdatedSecurePassword!2026",
            },
            format="json",
        )
        assert chg_resp.status_code == status.HTTP_200_OK

        logout_resp = self.client.post("/api/v1/auth/logout/")
        assert logout_resp.status_code == status.HTTP_200_OK
        assert self.client.get("/api/v1/auth/me/").status_code == status.HTTP_403_FORBIDDEN

        mail.outbox.clear()
        forgot_resp = self.client.post(
            "/api/v1/auth/password/forgot/",
            {"email": "shopper@solin.com"},
            format="json",
        )
        assert forgot_resp.status_code == status.HTTP_200_OK
        assert len(mail.outbox) == 1
        uid_match = re.search(r"uid=([^&\s]+)&token=([^\s]+)", mail.outbox[0].body)
        assert uid_match is not None
        uid_val, token_val = uid_match.group(1), uid_match.group(2)

        reset_resp = self.client.post(
            "/api/v1/auth/password/reset/",
            {
                "uid": uid_val,
                "token": token_val,
                "new_password": "RecoveredBeautyPassword!99",
                "new_password_confirm": "RecoveredBeautyPassword!99",
            },
            format="json",
        )
        assert reset_resp.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.check_password("RecoveredBeautyPassword!99") is True


@pytest.mark.django_db
class TestRoleBasedAccessControl:
    def test_customer_strictly_blocked_from_admin_portal_while_staff_roles_enforced(self):
        customer = User.objects.create_user(
            email="customer@solin.com",
            password="Password!2345",
            role=User.Role.CUSTOMER,
        )
        staff = User.objects.create_user(
            email="staff@solin.com",
            password="Password!2345",
            role=User.Role.STAFF,
        )
        admin_user = User.objects.create_user(
            email="admin@solin.com",
            password="Password!2345",
            role=User.Role.ADMIN,
        )
        super_admin = User.objects.create_superuser(
            email="root@solin.com",
            password="Password!2345",
        )

        client = APIClient()
        assert client.get("/api/v1/admin/access-check/").status_code in {
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        }

        client.force_authenticate(user=customer)
        assert client.get("/api/v1/admin/access-check/").status_code == status.HTTP_403_FORBIDDEN

        client.force_authenticate(user=staff)
        staff_res = client.get("/api/v1/admin/access-check/")
        assert staff_res.status_code == status.HTTP_200_OK
        assert staff_res.data["can_manage_cms"] is False
        assert staff_res.data["can_manage_roles"] is False

        client.force_authenticate(user=admin_user)
        admin_res = client.get("/api/v1/admin/access-check/")
        assert admin_res.status_code == status.HTTP_200_OK
        assert admin_res.data["can_manage_cms"] is True
        assert admin_res.data["can_manage_roles"] is False

        client.force_authenticate(user=super_admin)
        super_res = client.get("/api/v1/admin/access-check/")
        assert super_res.status_code == status.HTTP_200_OK
        assert super_res.data["can_manage_cms"] is True
        assert super_res.data["can_manage_roles"] is True


class TestMediaUploadValidatorsAndLocalFallback:
    def test_rejects_svg_and_non_image_files_while_storing_genuine_media(self, tmp_path, settings):
        settings.MEDIA_ROOT = tmp_path
        settings.CLOUDINARY_ENABLED = False

        svg_file = SimpleUploadedFile(
            "vector.svg",
            b"<svg xmlns='http://www.w3.org/2000/svg'><rect width='10' height='10'/></svg>",
            content_type="image/svg+xml",
        )
        with pytest.raises(ValidationError):
            validate_uploaded_image(svg_file)

        not_an_image_jpg = SimpleUploadedFile(
            "corrupt.jpg",
            b"PLAIN_ASCII_TEXT_NOT_A_VALID_JPEG_HEADER",
            content_type="image/jpeg",
        )
        with pytest.raises(ValidationError):
            validate_uploaded_image(not_an_image_jpg)

        buf = io.BytesIO()
        Image.new("RGB", (64, 64), color=(245, 236, 228)).save(buf, format="PNG")
        valid_png = SimpleUploadedFile("cream.png", buf.getvalue(), content_type="image/png")
        stored = MediaStorageService.upload_image(valid_png, folder="products")
        assert stored["provider"] == "local"
        assert stored["public_id"].startswith("local:products/")
        assert MediaStorageService.delete_media(stored["public_id"]) is True

        fake_mp4 = SimpleUploadedFile(
            "fake.mp4",
            b"NOT_A_VIDEO_HEADER_1234",
            content_type="video/mp4",
        )
        with pytest.raises(ValidationError):
            validate_uploaded_video(fake_mp4)

        genuine_mp4_header = SimpleUploadedFile(
            "hero.mp4",
            b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom",
            content_type="video/mp4",
        )
        validate_uploaded_video(genuine_mp4_header)
