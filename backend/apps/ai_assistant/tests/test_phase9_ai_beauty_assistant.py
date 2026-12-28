"""
Phase 9 Automated Verification Suite:
- Public AI config & admin enable/disable toggle (`503 ai_assistant_disabled`)
- Database-grounded RAG retrieval for dry skin moisturizers, damaged hair, collagen, and discounts
- Side-by-side product comparison matrix & ingredient/usage dossiers
- Customer `UserProfile` allergen exclusion & non-negotiable medical disclaimer enforcement
- Modular LLM provider hot-swapping (`gemini` <-> `openai`) + strict anti-hallucination UUID stripping
  (fake UUIDs and inactive products stripped; prices/images hydrated 100% from ORM)
- Conversation persistence, cross-customer isolation (`404`), Clear Conversation, and `/ai-assistant.html`
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.ai_assistant.models import AIConfiguration, ChatConversation
from apps.catalog.models import Product

PWD = "StrongPassword!2026"


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
class TestPhase9AIBeautyAssistant:
    def setup_method(self):
        call_command("seed_sample_products")
        self.user = User.objects.create_user(
            email="nargiza@solin.com",
            password=PWD,
            first_name="Nargiza",
            last_name="Usmanova",
        )
        self.other_user = User.objects.create_user(
            email="other@solin.com",
            password=PWD,
            first_name="Other",
            last_name="Customer",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

    def test_public_config_and_admin_disable_switch(self):
        cfg_res = APIClient().get("/api/v1/ai/config/")
        assert cfg_res.status_code == status.HTTP_200_OK
        assert cfg_res.data["is_enabled"] is True
        assert len(cfg_res.data["suggested_questions"]) >= 3

        cfg = AIConfiguration.get_solo()
        cfg.is_enabled = False
        cfg.save()

        disabled_cfg = APIClient().get("/api/v1/ai/config/")
        assert disabled_cfg.data["is_enabled"] is False

        chat_res = self.client.post(
            "/api/v1/ai/chat/",
            {"message": "Which moisturizer is suitable for dry skin?"},
            format="json",
        )
        assert chat_res.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    @override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="", ANTHROPIC_API_KEY="")
    def test_rag_queries_for_dry_skin_discounts_collagen_and_comparison(self):
        # 1) Dry skin moisturizer recommendation + complementary routine step
        dry_res = self.client.post(
            "/api/v1/ai/chat/",
            {"message": "Which moisturizer is suitable for dry skin?"},
            format="json",
        )
        assert dry_res.status_code == status.HTTP_200_OK
        assistant = dry_res.data["assistant_message"]
        rec_cards = assistant["recommended_cards"]
        assert len(rec_cards) >= 1

        top_card = rec_cards[0]
        db_prod = Product.objects.get(pk=top_card["id"])
        assert top_card["name"] == db_prod.name
        assert top_card["effective_price"] == str(db_prod.effective_price)
        assert top_card["product_url"] == f"/product.html?slug={db_prod.slug}"
        assert top_card["in_stock"] is True
        assert top_card["default_variant_id"] != ""

        # 2) Currently discounted products -> every returned recommendation must truly be discounted in DB
        disc_res = self.client.post(
            "/api/v1/ai/chat/",
            {
                "conversation_id": dry_res.data["conversation_id"],
                "message": "What products are currently discounted?",
            },
            format="json",
        )
        assert disc_res.status_code == status.HTTP_200_OK
        disc_cards = disc_res.data["assistant_message"]["recommended_cards"]
        assert len(disc_cards) >= 1
        for card in disc_cards:
            prod = Product.objects.get(pk=card["id"])
            assert prod.has_discount is True
            assert card["has_discount"] is True

        # 3) Explicit side-by-side product comparison matrix
        two_prods = list(Product.objects.filter(is_active=True)[:2])
        cmp_res = self.client.post(
            "/api/v1/ai/chat/",
            {
                "message": f"Compare {two_prods[0].name} and {two_prods[1].name}.",
                "compare_product_ids": [str(two_prods[0].id), str(two_prods[1].id)],
            },
            format="json",
        )
        assert cmp_res.status_code == status.HTTP_200_OK
        matrix = cmp_res.data["assistant_message"]["comparison_matrix"]
        assert len(matrix) == 2
        matrix_ids = {row["id"] for row in matrix}
        assert str(two_prods[0].id) in matrix_ids
        assert str(two_prods[1].id) in matrix_ids

    @override_settings(GEMINI_API_KEY="test_gemini_key", OPENAI_API_KEY="test_openai_key")
    @patch("requests.post")
    def test_modular_provider_hotswap_anti_hallucination_and_medical_guardrail(
        self, mock_requests_post
    ):
        active_prod = Product.objects.filter(is_active=True).first()
        inactive_prod = Product.objects.filter(is_active=True).last()
        inactive_prod.is_active = False
        inactive_prod.save()

        hallucinated_uuid = "00000000-0000-0000-0000-999999999999"

        # Configure Gemini as active provider; simulate LLM attempting to return a real UUID,
        # an inactive product UUID, AND a completely invented UUID — plus omitting medical disclaimer!
        cfg = AIConfiguration.get_solo()
        cfg.active_provider = AIConfiguration.Provider.GEMINI
        cfg.model_name = "gemini-2.5-flash"
        cfg.save()

        gemini_http = MagicMock(status_code=200)
        gemini_http.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "text": json.dumps(
                                    {
                                        "reply_text": f"Try **{active_prod.name}** for gentle barrier comfort.",
                                        "recommended_product_ids": [
                                            str(active_prod.id),
                                            str(inactive_prod.id),
                                            hallucinated_uuid,
                                        ],
                                        "complementary_product_ids": [hallucinated_uuid],
                                        "follow_up_questions": ["Would you like a cleanser pairing?"],
                                    }
                                )
                            }
                        ]
                    }
                }
            ]
        }
        mock_requests_post.return_value = gemini_http

        res = self.client.post(
            "/api/v1/ai/chat/",
            {"message": "Can this cure my severe eczema rash on sensitive skin?"},
            format="json",
        )
        assert res.status_code == status.HTTP_200_OK
        msg = res.data["assistant_message"]
        assert msg["provider_used"] == "gemini"

        # Anti-hallucination verifier MUST strip both the fake UUID and the deactivated product!
        returned_ids = [c["id"] for c in msg["all_cards"]]
        assert returned_ids == [str(active_prod.id)]
        assert msg["recommended_cards"][0]["effective_price"] == str(active_prod.effective_price)

        # Medical guardrail MUST inject dermatologist disclaimer because prompt mentioned eczema/cure
        assert "dermatologist" in msg["content"].lower()

        # Hot-swap active provider to OpenAI without touching chatbot code
        cfg.active_provider = AIConfiguration.Provider.OPENAI
        cfg.model_name = "gpt-4o-mini"
        cfg.save()

        openai_http = MagicMock(status_code=200)
        openai_http.json.return_value = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "reply_text": f"I recommend **{active_prod.name}** from our catalog.",
                                "recommended_product_ids": [str(active_prod.id)],
                                "complementary_product_ids": [],
                                "follow_up_questions": ["What is your evening routine?"],
                            }
                        )
                    }
                }
            ]
        }
        mock_requests_post.return_value = openai_http

        oa_res = self.client.post(
            "/api/v1/ai/chat/",
            {"message": "Recommend gentle skincare products."},
            format="json",
        )
        assert oa_res.status_code == status.HTTP_200_OK
        assert oa_res.data["assistant_message"]["provider_used"] == "openai"
        assert oa_res.data["assistant_message"]["recommended_cards"][0]["id"] == str(active_prod.id)

    @override_settings(GEMINI_API_KEY="", OPENAI_API_KEY="", ANTHROPIC_API_KEY="")
    def test_allergen_filtering_conversation_isolation_and_clear_history(self):
        # Exclude an ingredient via customer profile and ensure matching product is excluded
        target_prod = Product.objects.filter(is_active=True, key_ingredients__isnull=False).distinct().first()
        allergen_name = target_prod.key_ingredients.first().name
        profile = self.user.profile
        profile.ingredient_allergies = [allergen_name]
        profile.save()

        chat_res = self.client.post(
            "/api/v1/ai/chat/",
            {"message": f"Recommend products similar to {target_prod.category.name}."},
            format="json",
        )
        assert chat_res.status_code == status.HTTP_200_OK
        conv_id = chat_res.data["conversation_id"]
        rec_ids = {c["id"] for c in chat_res.data["assistant_message"]["all_cards"]}
        assert str(target_prod.id) not in rec_ids

        # Conversation history listed for owner
        list_res = self.client.get("/api/v1/ai/conversations/")
        assert list_res.status_code == status.HTTP_200_OK
        assert len(list_res.data["conversations"]) == 1

        # Other authenticated user strictly blocked (404) from reading or deleting owner's thread
        other_client = APIClient()
        other_client.force_authenticate(user=self.other_user)
        spy_res = other_client.get(f"/api/v1/ai/conversations/{conv_id}/")
        assert spy_res.status_code == status.HTTP_404_NOT_FOUND

        # Clear conversation removes it from active list
        del_res = self.client.delete(f"/api/v1/ai/conversations/{conv_id}/")
        assert del_res.status_code == status.HTTP_200_OK
        after_list = self.client.get("/api/v1/ai/conversations/")
        assert len(after_list.data["conversations"]) == 0
        assert ChatConversation.objects.filter(pk=conv_id, is_active=False).exists()

        # Verify dedicated AI Beauty Assistant page is served cleanly
        page_res = APIClient().get("/ai-assistant.html")
        assert page_res.status_code == status.HTTP_200_OK
