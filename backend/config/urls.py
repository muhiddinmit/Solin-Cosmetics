"""Root URL Configuration for Solin Cosmetics Marketplace."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.urls import include, path, re_path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.urls import customer_urlpatterns
from apps.catalog.views import CustomerWishlistRemoveView, CustomerWishlistView
from apps.orders.urls import checkout_urlpatterns
from .frontend_gateway import serve_frontend


class HealthCheckView(APIView):
    """Infrastructure readiness & health probe endpoint."""

    permission_classes = [AllowAny]

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1;")
            cursor.fetchone()
        return Response(
            {
                "status": "healthy",
                "service": "solin-cosmetics-api",
                "database_vendor": connection.vendor,
                "cloudinary_enabled": getattr(settings, "CLOUDINARY_ENABLED", False),
                "redis_configured": bool(getattr(settings, "REDIS_URL", "")),
            }
        )


urlpatterns = [
    path(settings.DJANGO_ADMIN_URL, admin.site.urls),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/v1/cms/", include("apps.cms.urls")),
    path("api/v1/catalog/", include("apps.catalog.urls")),
    path("api/v1/reviews/", include("apps.reviews.urls")),
    path("api/v1/cart/", include("apps.cart.urls")),
    path("api/v1/checkout/", include(checkout_urlpatterns)),
    path("api/v1/orders/", include("apps.orders.urls")),
    path("api/v1/payments/", include("apps.payments.urls")),
    path("api/v1/ai/", include("apps.ai_assistant.urls")),
    path("api/v1/customer/", include(customer_urlpatterns)),
    path("api/v1/customer/wishlist/", CustomerWishlistView.as_view(), name="customer-wishlist"),
    path(
        "api/v1/customer/wishlist/<uuid:product_id>/",
        CustomerWishlistRemoveView.as_view(),
        name="customer-wishlist-remove",
    ),
    path("api/v1/admin/", include("apps.admin_portal.urls")),
]

urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Serve pure HTML5/CSS3/ES6+ frontend entry points and assets
urlpatterns += [
    path("", serve_frontend, {"resource_path": ""}, name="frontend-home"),
    re_path(
        r"^(?!api/|media/|static/|django-admin/)(?P<resource_path>.*)$",
        serve_frontend,
        name="frontend-asset",
    ),
]
