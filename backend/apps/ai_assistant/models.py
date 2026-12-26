"""AI Beauty Assistant configuration and persistent conversation history models."""
from __future__ import annotations

from decimal import Decimal
from django.conf import settings
from django.db import models

from apps.common.models import TimeStampedUUIDModel


DEFAULT_SUGGESTED_QUESTIONS = [
    "Which moisturizer is suitable for dry skin?",
    "Recommend gentle skincare products for sensitive skin.",
    "Which shampoo is best for damaged hair?",
    "What collagen & inner beauty supplements do you have?",
    "What products are currently discounted?",
]

DEFAULT_SYSTEM_INSTRUCTIONS = (
    "You are Solin Beauty Concierge, an expert cosmetics and skincare advisor for Solin Cosmetics. "
    "Recommend ONLY real products supplied in the verified database context. "
    "Never invent product names, prices, discounts, ingredients, or stock availability. "
    "Ask helpful clarifying questions when skin or hair type is unknown, explain why each product fits, "
    "and suggest complementary routine steps where helpful. "
    "Never diagnose medical conditions or replace a licensed dermatologist or physician."
)


class AIConfiguration(TimeStampedUUIDModel):
    """Admin-manageable singleton configuration for the AI Beauty Assistant."""

    class Provider(models.TextChoices):
        GEMINI = "gemini", "Google Gemini"
        OPENAI = "openai", "OpenAI"
        ANTHROPIC = "anthropic", "Anthropic Claude"

    singleton_key = models.CharField(max_length=20, default="default", unique=True)
    is_enabled = models.BooleanField(default=True)
    active_provider = models.CharField(
        max_length=20,
        choices=Provider.choices,
        default=Provider.GEMINI,
    )
    model_name = models.CharField(max_length=80, default="gemini-2.5-flash")
    temperature = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal("0.30"),
    )
    max_tokens = models.PositiveIntegerField(default=900)
    system_instructions = models.TextField(default=DEFAULT_SYSTEM_INSTRUCTIONS)
    welcome_message = models.CharField(
        max_length=320,
        default="Welcome to Solin Beauty Concierge. Tell me about your skin or hair goals, and I will curate products tailored to you.",
    )
    suggested_questions = models.JSONField(default=list, blank=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = "ai_configuration"

    @classmethod
    def get_solo(cls) -> "AIConfiguration":
        obj, _ = cls.objects.get_or_create(
            singleton_key="default",
            defaults={"suggested_questions": list(DEFAULT_SUGGESTED_QUESTIONS)},
        )
        return obj


class ChatConversation(TimeStampedUUIDModel):
    """Customer or guest beauty consultation session."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="chat_conversations",
    )
    guest_session_key = models.CharField(max_length=64, blank=True, db_index=True)
    title = models.CharField(max_length=160, default="Beauty Consultation")
    customer_context_snapshot = models.JSONField(default=dict, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "ai_chat_conversation"
        ordering = ["-updated_at"]


class ChatMessage(TimeStampedUUIDModel):
    """Individual message turn with database-verified product cards."""

    class Role(models.TextChoices):
        USER = "USER", "User"
        ASSISTANT = "ASSISTANT", "Assistant"
        SYSTEM = "SYSTEM", "System"

    conversation = models.ForeignKey(
        ChatConversation,
        on_delete=models.CASCADE,
        related_name="messages",
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    content = models.TextField()
    recommended_products = models.ManyToManyField(
        "catalog.Product",
        blank=True,
        related_name="chat_recommendations",
    )
    recommended_cards_snapshot = models.JSONField(default=list, blank=True)
    follow_up_suggestions = models.JSONField(default=list, blank=True)
    provider_used = models.CharField(max_length=30, blank=True)
    model_used = models.CharField(max_length=80, blank=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        db_table = "ai_chat_message"
        ordering = ["created_at"]
