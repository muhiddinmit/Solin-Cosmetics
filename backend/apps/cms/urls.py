from django.urls import path

from .views import (
    AboutPagePublicView,
    ContactInquiryCreateView,
    HomepagePayloadView,
    NewsletterSubscribeView,
    PublicSettingsView,
)

app_name = "cms"

urlpatterns = [
    path("settings/", PublicSettingsView.as_view(), name="settings"),
    path("homepage/", HomepagePayloadView.as_view(), name="homepage"),
    path("about/", AboutPagePublicView.as_view(), name="about"),
    path("contact/", ContactInquiryCreateView.as_view(), name="contact-submit"),
    path("newsletter/subscribe/", NewsletterSubscribeView.as_view(), name="newsletter-subscribe"),
]
