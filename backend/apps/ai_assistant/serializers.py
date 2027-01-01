"""Serializers for AI Beauty Assistant chat requests and conversation history."""
from __future__ import annotations

from rest_framework import serializers

from .models import ChatConversation, ChatMessage


class ChatTurnInputSerializer(serializers.Serializer):
    message = serializers.CharField(max_length=1500, trim_whitespace=True)
    conversation_id = serializers.UUIDField(required=False, allow_null=True)
    compare_product_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        allow_empty=True,
        max_length=4,
    )


class ChatMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChatMessage
        fields = [
            "id",
            "role",
            "content",
            "recommended_cards_snapshot",
            "follow_up_suggestions",
            "provider_used",
            "model_used",
            "latency_ms",
            "created_at",
        ]


class ChatConversationSummarySerializer(serializers.ModelSerializer):
    message_count = serializers.SerializerMethodField()

    class Meta:
        model = ChatConversation
        fields = [
            "id",
            "title",
            "message_count",
            "created_at",
            "updated_at",
        ]

    def get_message_count(self, obj: ChatConversation) -> int:
        annotated = getattr(obj, "annotated_message_count", None)
        if annotated is not None:
            return int(annotated)
        return obj.messages.count()


class ChatConversationDetailSerializer(serializers.ModelSerializer):
    messages = ChatMessageSerializer(many=True, read_only=True)

    class Meta:
        model = ChatConversation
        fields = [
            "id",
            "title",
            "customer_context_snapshot",
            "created_at",
            "updated_at",
            "messages",
        ]
