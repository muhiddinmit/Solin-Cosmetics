from django.contrib import admin
from .models import (
    AboutPageContent,
    ContactMessage,
    HeroContent,
    NewsletterSubscriber,
    PromotionalBanner,
    WebsiteSettings,
)

admin.site.register(HeroContent)
admin.site.register(WebsiteSettings)
admin.site.register(PromotionalBanner)
admin.site.register(AboutPageContent)
admin.site.register(ContactMessage)
admin.site.register(NewsletterSubscriber)
