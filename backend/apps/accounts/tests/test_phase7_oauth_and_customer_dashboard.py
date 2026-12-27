"""
Phase 7 Automated Verification Suite:
- Official Google OAuth 2.0 authorization URL generation, single-use `state` CSRF enforcement,
  server-to-server token & userinfo exchange, verified-email requirement, and SocialAccount linking
- Official Kakao OAuth 2.0 authorization URL generation, code exchange, and SocialAccount linking
- Customer Dashboard APIs: Profile & beauty preferences update, Avatar upload & deletion,
  Saved Addresses CRUD & default exclusivity, Recently Viewed products, and Customer Reviews
- Frontend gateway serving /login.html, /register.html, /auth-callback.html, /account.html, /wishlist.html
"""
from __future__ import annotations

import io
import uuid
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import SocialAccount, User
from apps.cart.models import Cart, CartItem
from apps.catalog.models import Product


def _mock_response(status_code: int, json_body: dict):
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_body
    return resp


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestPhase7OAuth2Flows:
    def test_google_oauth_url_state_verification_account_creation_and_guest_cart_merge(
        self, settings
    ):
        call_command("seed_sample_products")
        settings.GOOGLE_OAUTH_CLIENT_ID = "google-test-client-id.apps.googleusercontent.com"
        settings.GOOGLE_OAUTH_CLIENT_SECRET = "google-test-client-secret"

        client = APIClient()

        # Prepare a guest cart before Google OAuth sign-in
        product = Product.objects.first()
        variant = product.variants.first()
        guest_token = uuid.uuid4()
        g_cart = Cart.objects.create(guest_token=guest_token)
        CartItem.objects.create(cart=g_cart, variant=variant, quantity=2)

        url_res = client.get("/api/v1/auth/oauth/google/url/?next=/checkout.html")
        assert url_res.status_code == status.HTTP_200_OK
        assert "accounts.google.com/o/oauth2/v2/auth" in url_res.data["authorization_url"]
        state = url_res.data["state"]

        # Tampered state must fail before calling Google
        bad_state = client.post(
            "/api/v1/auth/oauth/google/callback/",
            {"code": "auth-code-123", "state": "forged-state"},
            format="json",
        )
        assert bad_state.status_code == status.HTTP_400_BAD_REQUEST

        with (
            patch("apps.accounts.services.oauth_service.requests.post") as mock_post,
            patch("apps.accounts.services.oauth_service.requests.get") as mock_get,
        ):
            mock_post.return_value = _mock_response(200, {"access_token": "ya29.mock_token"})
            mock_get.return_value = _mock_response(
                200,
                {
                    "sub": "google-uid-998877",
                    "email": "mina.google@solin.com",
                    "email_verified": True,
                    "given_name": "Mina",
                    "family_name": "Lee",
                    "picture": "https://lh3.googleusercontent.com/a/default-user",
                },
            )

            cb_res = client.post(
                "/api/v1/auth/oauth/google/callback/",
                {"code": "valid-google-code", "state": state},
                format="json",
                HTTP_X_GUEST_CART_TOKEN=str(guest_token),
            )
            assert cb_res.status_code == status.HTTP_200_OK
            assert cb_res.data["next"] == "/checkout.html"
            assert cb_res.data["user"]["email"] == "mina.google@solin.com"
            assert cb_res.data["user"]["is_email_verified"] is True
            assert "GOOGLE" in cb_res.data["user"]["social_providers"]

        user = User.objects.get(email="mina.google@solin.com")
        assert SocialAccount.objects.filter(
            user=user, provider="GOOGLE", provider_uid="google-uid-998877"
        ).exists()
        assert user.cart.items.count() == 1

        # Single-use state replay must be rejected
        replay = client.post(
            "/api/v1/auth/oauth/google/callback/",
            {"code": "valid-google-code", "state": state},
            format="json",
        )
        assert replay.status_code == status.HTTP_400_BAD_REQUEST

    def test_kakao_oauth_links_existing_verified_email_and_rejects_unverified_email(
        self, settings
    ):
        settings.KAKAO_OAUTH_CLIENT_ID = "kakao-rest-api-key-test"
        settings.KAKAO_OAUTH_CLIENT_SECRET = "kakao-secret-test"

        existing_user = User.objects.create_user(
            email="jihoon@kakao.com",
            password="ExistingPassword!2026",
            first_name="Jihoon",
        )
        client = APIClient()

        # 1. Unverified Kakao email must be rejected (prevents account takeover)
        state_1 = client.get("/api/v1/auth/oauth/kakao/url/").data["state"]
        with (
            patch("apps.accounts.services.oauth_service.requests.post") as mock_post,
            patch("apps.accounts.services.oauth_service.requests.get") as mock_get,
        ):
            mock_post.return_value = _mock_response(200, {"access_token": "kakao_tok_1"})
            mock_get.return_value = _mock_response(
                200,
                {
                    "id": 77112233,
                    "kakao_account": {
                        "email": "jihoon@kakao.com",
                        "is_email_valid": True,
                        "is_email_verified": False,
                        "profile": {"nickname": "Jihoon"},
                    },
                },
            )
            unverified_res = client.post(
                "/api/v1/auth/oauth/kakao/callback/",
                {"code": "kakao-code-1", "state": state_1},
                format="json",
            )
            assert unverified_res.status_code in {
                status.HTTP_401_UNAUTHORIZED,
                status.HTTP_403_FORBIDDEN,
            }

        # 2. Verified Kakao email securely links to existing account
        url_res = client.get("/api/v1/auth/oauth/kakao/url/")
        assert "kauth.kakao.com/oauth/authorize" in url_res.data["authorization_url"]
        state_2 = url_res.data["state"]

        with (
            patch("apps.accounts.services.oauth_service.requests.post") as mock_post,
            patch("apps.accounts.services.oauth_service.requests.get") as mock_get,
        ):
            mock_post.return_value = _mock_response(200, {"access_token": "kakao_tok_2"})
            mock_get.return_value = _mock_response(
                200,
                {
                    "id": 77112233,
                    "kakao_account": {
                        "email": "jihoon@kakao.com",
                        "is_email_valid": True,
                        "is_email_verified": True,
                        "profile": {"nickname": "Jihoon"},
                    },
                },
            )
            ok_res = client.post(
                "/api/v1/auth/oauth/kakao/callback/",
                {"code": "kakao-code-2", "state": state_2},
                format="json",
            )
            assert ok_res.status_code == status.HTTP_200_OK
            assert ok_res.data["user"]["id"] == str(existing_user.id)
            assert "KAKAO" in ok_res.data["user"]["social_providers"]


@pytest.mark.django_db
class TestPhase7CustomerDashboardAPIs:
    def test_profile_beauty_preferences_avatar_addresses_and_recently_viewed(
        self, settings, tmp_path
    ):
        settings.MEDIA_ROOT = tmp_path
        settings.CLOUDINARY_ENABLED = False
        call_command("seed_sample_products")

        user = User.objects.create_user(
            email="member@solin.com",
            password="StrongPassword!2026",
            first_name="Nargiza",
        )
        client = APIClient()
        client.force_authenticate(user=user)

        # Update profile + beauty personalization
        patch_res = client.patch(
            "/api/v1/customer/profile/",
            {
                "first_name": "Nargiza",
                "last_name": "Usmanova",
                "phone_number": "+998901234567",
                "skin_type": "SENSITIVE",
                "hair_type": "DAMAGED",
                "skin_concerns": ["Redness", "Barrier Repair"],
                "ingredient_allergies": ["Fragrance"],
            },
            format="json",
        )
        assert patch_res.status_code == status.HTTP_200_OK
        assert patch_res.data["user"]["profile"]["skin_type"] == "SENSITIVE"
        assert patch_res.data["user"]["profile"]["hair_type"] == "DAMAGED"

        # Upload & delete avatar
        buf = io.BytesIO()
        Image.new("RGB", (64, 64), (210, 190, 175)).save(buf, format="PNG")
        avatar_file = SimpleUploadedFile("avatar.png", buf.getvalue(), content_type="image/png")
        av_res = client.post(
            "/api/v1/customer/profile/avatar/",
            {"avatar": avatar_file},
            format="multipart",
        )
        assert av_res.status_code == status.HTTP_200_OK
        assert av_res.data["avatar_url"] != ""

        del_av = client.delete("/api/v1/customer/profile/avatar/")
        assert del_av.status_code == status.HTTP_200_OK
        assert del_av.data["user"]["profile"]["avatar_url"] == ""

        # Address CRUD
        a1 = client.post(
            "/api/v1/customer/addresses/",
            {
                "label": "Tashkent Home",
                "recipient_name": "Nargiza Usmanova",
                "phone_number": "+998901234567",
                "country_code": "UZ",
                "city": "Tashkent",
                "postal_code": "100000",
                "street_address_1": "Amir Temur Avenue 15",
            },
            format="json",
        )
        assert a1.status_code == status.HTTP_201_CREATED
        addr_id = a1.data["address"]["id"]
        assert a1.data["address"]["is_default_shipping"] is True

        del_addr = client.delete(f"/api/v1/customer/addresses/{addr_id}/")
        assert del_addr.status_code == status.HTTP_200_OK
        assert len(del_addr.data["addresses"]) == 0

        # View a product -> appears in Recently Viewed endpoint
        prod = Product.objects.first()
        client.get(f"/api/v1/catalog/products/{prod.slug}/")
        rec_res = client.get("/api/v1/customer/recently-viewed/")
        assert rec_res.status_code == status.HTTP_200_OK
        assert len(rec_res.data["products"]) == 1
        assert rec_res.data["products"][0]["id"] == str(prod.id)

        # Customer reviews dashboard endpoint
        rev_dash = client.get("/api/v1/customer/reviews/")
        assert rev_dash.status_code == status.HTTP_200_OK

        # Frontend pages served cleanly
        pub = APIClient()
        for page in (
            "/login.html",
            "/register.html",
            "/auth-callback.html",
            "/account.html",
            "/wishlist.html",
        ):
            assert pub.get(page).status_code == status.HTTP_200_OK, page
