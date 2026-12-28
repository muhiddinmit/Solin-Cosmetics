"""REST API Views for Solin AI Beauty Concierge."""
from __future__ import annotations

from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .serializers import (
    ChatConversationDetailSerializer,
    ChatConversationSummarySerializer,
    ChatTurnInputSerializer,
)
from .services import (
    clear_actor_conversation,
    get_actor_conversation,
    get_public_ai_config,
    handle_chat_turn,
    list_actor_conversations,
)


class PublicAIConfigView(APIView):
    """Returns live AI enablement, welcome message, and suggested starter prompts."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response(get_public_ai_config())


class AIChatTurnView(APIView):
    """Executes a RAG-grounded beauty consultation turn with rate limiting."""

    permission_classes = [AllowAny]
    throttle_scope = "ai_chat"

    def post(self, request):
        serializer = ChatTurnInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        compare_ids = [str(uid) for uid in (data.get("compare_product_ids") or [])]
        payload = handle_chat_turn(
            request,
            message_text=data["message"],
            conversation_id=data.get("conversation_id"),
            compare_product_ids=compare_ids,
        )
        return Response(payload, status=status.HTTP_200_OK)


class AIConversationListClearView(APIView):
    """Lists or clears active conversations strictly scoped to the current user/session."""

    permission_classes = [AllowAny]

    def get(self, request):
        convs = list_actor_conversations(request)
        return Response(
            {
                "conversations": ChatConversationSummarySerializer(convs, many=True).data
            }
        )

    def delete(self, request):
        cleared = clear_actor_conversation(request)
        return Response({"success": True, "cleared_count": cleared})


class AIConversationDetailView(APIView):
    """Retrieves or clears a single conversation strictly scoped to its owner."""

    permission_classes = [AllowAny]

    def get(self, request, conversation_id):
        conv = get_actor_conversation(request, conversation_id)
        return Response(
            {"conversation": ChatConversationDetailSerializer(conv).data}
        )

    def delete(self, request, conversation_id):
        clear_actor_conversation(request, conversation_id=conversation_id)
        return Response({"success": True, "cleared": True})
