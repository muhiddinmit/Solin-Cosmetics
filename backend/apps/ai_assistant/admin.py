from django.contrib import admin
from .models import AIConfiguration, ChatConversation, ChatMessage

admin.site.register(AIConfiguration)
admin.site.register(ChatConversation)
admin.site.register(ChatMessage)
