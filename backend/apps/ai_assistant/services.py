"""
End-to-End AI Beauty Concierge Orchestration Service.
Connects session/customer conversation history, PostgreSQL RAG retrieval,
admin-configurable modular LLM providers, and strict post-LLM database verification.
"""
from __future__ import annotations

import logging
import time
from typing import Any

logger = logging.getLogger(__name__)

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from rest_framework import status
from rest_framework.exceptions import APIException, NotFound, ValidationError

from .models import (
    AIConfiguration,
    ChatConversation,
    ChatMessage,
    DEFAULT_SUGGESTED_QUESTIONS,
)
from .providers.base import LLMProviderError
from .providers.factory import resolve_llm_provider
from .rag.intent_parser import parse_beauty_intent
from .rag.prompts import build_rag_system_prompt
from .rag.retriever import retrieve_rag_candidates
from .rag.verifier import verify_and_hydrate_llm_output


class AIAssistantDisabledError(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "The AI Beauty Concierge is temporarily offline."
    default_code = "ai_assistant_disabled"


def ensure_guest_session_key(request) -> str:
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key or ""


def build_customer_profile_context(user) -> dict[str, Any]:
    if not user or not user.is_authenticated:
        return {}
    profile = getattr(user, "profile", None)
    if not profile:
        return {"first_name": user.first_name}
    return {
        "first_name": user.first_name,
        "skin_type": profile.skin_type,
        "hair_type": profile.hair_type,
        "skin_concerns": profile.skin_concerns or [],
        "ingredient_allergies": profile.ingredient_allergies or [],
    }


def get_public_ai_config() -> dict[str, Any]:
    cfg = AIConfiguration.get_solo()
    enabled = bool(settings.AI_ASSISTANT_ENABLED and cfg.is_enabled)
    suggestions = cfg.suggested_questions or list(DEFAULT_SUGGESTED_QUESTIONS)
    return {
        "is_enabled": enabled,
        "welcome_message": cfg.welcome_message,
        "suggested_questions": suggestions[:6],
        "active_provider": cfg.active_provider,
        "disclaimer": (
            "Solin Beauty Concierge recommends real products from our live catalog and "
            "does not provide medical diagnoses or replace dermatological advice."
        ),
    }


def list_actor_conversations(request) -> list[ChatConversation]:
    if request.user and request.user.is_authenticated:
        return list(
            ChatConversation.objects.filter(user=request.user, is_active=True)
            .annotate(annotated_message_count=Count("messages"))
            .order_by("-updated_at")[:30]
        )
    skey = request.session.session_key
    if not skey:
        return []
    return list(
        ChatConversation.objects.filter(
            user__isnull=True,
            guest_session_key=skey,
            is_active=True,
        )
        .annotate(annotated_message_count=Count("messages"))
        .order_by("-updated_at")[:10]
    )


def get_actor_conversation(request, conversation_id) -> ChatConversation:
    qs = ChatConversation.objects.prefetch_related("messages").filter(
        pk=conversation_id,
        is_active=True,
    )
    if request.user and request.user.is_authenticated:
        conv = qs.filter(user=request.user).first()
    else:
        skey = request.session.session_key
        conv = qs.filter(user__isnull=True, guest_session_key=skey).first() if skey else None
    if not conv:
        raise NotFound("Conversation not found.")
    return conv


def clear_actor_conversation(request, conversation_id=None) -> int:
    """Soft-clears a specific conversation or all active conversations for the current user/guest."""
    if conversation_id:
        conv = get_actor_conversation(request, conversation_id)
        conv.is_active = False
        conv.save(update_fields=["is_active", "updated_at"])
        return 1

    if request.user and request.user.is_authenticated:
        return ChatConversation.objects.filter(
            user=request.user, is_active=True
        ).update(is_active=False)

    skey = request.session.session_key
    if not skey:
        return 0
    return ChatConversation.objects.filter(
        user__isnull=True, guest_session_key=skey, is_active=True
    ).update(is_active=False)


def _resolve_or_create_conversation(
    request,
    *,
    conversation_id=None,
    first_message_text: str,
) -> ChatConversation:
    is_auth = bool(request.user and request.user.is_authenticated)
    if conversation_id:
        return get_actor_conversation(request, conversation_id)

    title = first_message_text.strip()[:72]
    if len(first_message_text.strip()) > 72:
        title += "…"

    if is_auth:
        return ChatConversation.objects.create(
            user=request.user,
            title=title or "Beauty Consultation",
            customer_context_snapshot=build_customer_profile_context(request.user),
        )

    skey = ensure_guest_session_key(request)
    return ChatConversation.objects.create(
        user=None,
        guest_session_key=skey,
        title=title or "Guest Beauty Consultation",
    )


def handle_chat_turn(
    request,
    *,
    message_text: str,
    conversation_id=None,
    compare_product_ids: list[str] | None = None,
) -> dict[str, Any]:
    """
    Executes a full RAG consultation turn:
    1. Checks admin enable/disable switch (`AIConfiguration.is_enabled`).
    2. Loads/creates `ChatConversation` and merges customer profile preferences.
    3. Parses beauty intent and retrieves real in-stock PostgreSQL candidates + routine pairings.
    4. Invokes the configured modular LLM provider (with automatic resilient DB-grounded fallback).
    5. Verifies every recommended product UUID against PostgreSQL and snapshots verified cards.
    """
    cfg = AIConfiguration.get_solo()
    if not settings.AI_ASSISTANT_ENABLED or not cfg.is_enabled:
        raise AIAssistantDisabledError()

    cleaned_msg = (message_text or "").strip()
    if not cleaned_msg:
        raise ValidationError({"message": "Please enter a beauty question or concern."})
    if len(cleaned_msg) > 1500:
        raise ValidationError({"message": "Question cannot exceed 1,500 characters."})

    conv = _resolve_or_create_conversation(
        request,
        conversation_id=conversation_id,
        first_message_text=cleaned_msg,
    )

    prior_snapshot = dict(conv.customer_context_snapshot or {})
    live_profile = build_customer_profile_context(request.user)
    merged_profile = {**prior_snapshot, **live_profile}

    intent = parse_beauty_intent(cleaned_msg, prior_context=prior_snapshot)
    if compare_product_ids and len(compare_product_ids) >= 2:
        intent.is_comparison = True

    # Persist newly mentioned skin/hair preferences into conversation memory
    if intent.skin_types:
        prior_snapshot["remembered_skin_types"] = intent.skin_types
    if intent.hair_types:
        prior_snapshot["remembered_hair_types"] = intent.hair_types

    rag_context = retrieve_rag_candidates(
        intent,
        customer_profile=merged_profile,
        explicit_product_ids=compare_product_ids,
        max_candidates=6,
    )

    history_qs = list(conv.messages.order_by("-created_at")[:8])
    history_qs.reverse()
    conversation_messages = [
        {"role": m.role, "content": m.content}
        for m in history_qs
    ]
    conversation_messages.append({"role": ChatMessage.Role.USER, "content": cleaned_msg})

    system_prompt = build_rag_system_prompt(cfg)
    primary_provider, fallback_provider = resolve_llm_provider(cfg.active_provider)

    t0 = time.perf_counter()
    try:
        llm_res = primary_provider.generate_structured_advice(
            system_prompt=system_prompt,
            conversation_messages=conversation_messages,
            rag_context=rag_context,
            model_name=cfg.model_name,
            temperature=float(cfg.temperature),
            max_tokens=int(cfg.max_tokens),
        )
    except (LLMProviderError, Exception) as exc:
        logger.warning(
            "Primary LLM provider '%s' failed (%s); falling back to '%s'.",
            primary_provider.provider_code,
            exc,
            fallback_provider.provider_code,
        )
        llm_res = fallback_provider.generate_structured_advice(
            system_prompt=system_prompt,
            conversation_messages=conversation_messages,
            rag_context=rag_context,
            model_name=cfg.model_name,
            temperature=float(cfg.temperature),
            max_tokens=int(cfg.max_tokens),
        )
    latency_ms = max(1, int((time.perf_counter() - t0) * 1000))

    verified = verify_and_hydrate_llm_output(
        reply_text=llm_res.reply_text,
        recommended_ids=llm_res.recommended_product_ids,
        complementary_ids=llm_res.complementary_product_ids,
        follow_up_questions=llm_res.follow_up_questions,
        rag_context=rag_context,
        intent=intent,
    )

    snapshot_payload = verified["all_cards"]

    with transaction.atomic():
        user_msg = ChatMessage.objects.create(
            conversation=conv,
            role=ChatMessage.Role.USER,
            content=cleaned_msg,
        )
        assistant_msg = ChatMessage.objects.create(
            conversation=conv,
            role=ChatMessage.Role.ASSISTANT,
            content=verified["reply_text"],
            recommended_cards_snapshot=snapshot_payload,
            follow_up_suggestions=verified["follow_up_questions"],
            provider_used=llm_res.provider_used,
            model_used=llm_res.model_used,
            latency_ms=latency_ms,
        )
        if verified["recommended_products_orm"]:
            assistant_msg.recommended_products.set(verified["recommended_products_orm"])

        conv.customer_context_snapshot = {**prior_snapshot, **live_profile}
        conv.save(update_fields=["customer_context_snapshot", "updated_at"])

    return {
        "conversation_id": str(conv.id),
        "conversation_title": conv.title,
        "user_message": {
            "id": str(user_msg.id),
            "role": user_msg.role,
            "content": user_msg.content,
            "created_at": user_msg.created_at.isoformat(),
        },
        "assistant_message": {
            "id": str(assistant_msg.id),
            "role": assistant_msg.role,
            "content": assistant_msg.content,
            "recommended_cards": verified["recommended_cards"],
            "complementary_cards": verified["complementary_cards"],
            "all_cards": verified["all_cards"],
            "comparison_matrix": verified["comparison_matrix"],
            "follow_up_suggestions": verified["follow_up_questions"],
            "provider_used": assistant_msg.provider_used,
            "model_used": assistant_msg.model_used,
            "latency_ms": assistant_msg.latency_ms,
            "created_at": assistant_msg.created_at.isoformat(),
        },
    }
