"""Root URL Configuration for Solin Cosmetics Marketplace."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.db import connection
from django.urls import include, path
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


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
    path("api/v1/admin/", include("apps.admin_portal.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
