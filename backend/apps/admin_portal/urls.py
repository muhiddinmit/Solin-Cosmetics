from django.urls import path
from .views import AdminAccessCheckView

app_name = "admin_portal"

urlpatterns = [
    path("access-check/", AdminAccessCheckView.as_view(), name="access-check"),
]
