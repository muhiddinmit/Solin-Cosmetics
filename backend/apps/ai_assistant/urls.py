"""URL routes for `/api/v1/ai/*`."""
from django.urls import path

from .views import (
    AIChatTurnView,
    AIConversationDetailView,
    AIConversationListClearView,
    PublicAIConfigView,
)

app_name = "ai_assistant"

urlpatterns = [
    path("config/", PublicAIConfigView.as_view(), name="config"),
    path("chat/", AIChatTurnView.as_view(), name="chat"),
    path("conversations/", AIConversationListClearView.as_view(), name="conversations"),
    path(
        "conversations/<uuid:conversation_id>/",
        AIConversationDetailView.as_view(),
        name="conversation-detail",
    ),
]
