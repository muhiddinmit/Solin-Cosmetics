"""
Dedicated Admin Authentication & Executive Overview views.
Isolated from customer storefront sessions via `AdminTokenAuthentication`.
"""
from __future__ import annotations

from django.contrib.auth import authenticate
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import APIException, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.common.permissions import IsAdminOrAbove, IsStaffOrAbove, IsSuperAdmin
from .authentication import AdminTokenAuthentication, create_admin_session
from .models import AdminActivityLog
from .serializers import AdminOperatorSerializer
from .services.analytics_service import build_dashboard_overview_metrics
from .services.audit_service import record_admin_action


class InvalidAdminCredentials(APIException):
    """Always HTTP 401 (AuthenticationFailed degrades to 403 on views without authenticators)."""

    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Invalid administrator email or password."
    default_code = "authentication_failed"


def build_role_capabilities(user: User) -> dict[str, bool]:
    is_admin = user.role in {User.Role.ADMIN, User.Role.SUPER_ADMIN} or user.is_superuser
    is_super = user.role == User.Role.SUPER_ADMIN or user.is_superuser
    return {
        "can_manage_products": True,
        "can_manage_orders": True,
        "can_moderate_reviews": True,
        "can_manage_coupons": True,
        "can_manage_inquiries": True,
        "can_manage_categories": is_admin,
        "can_process_refunds": is_admin,
        "can_manage_customers": is_admin,
        "can_manage_cms": is_admin,
        "can_manage_ai": is_admin,
        "can_view_audit_logs": is_admin,
        "can_assign_roles": is_super,
    }


class AdminBaseAPIView(APIView):
    """Base APIView enforcing dedicated AdminTokenAuthentication and Staff+ RBAC."""

    authentication_classes = [AdminTokenAuthentication]
    permission_classes = [IsStaffOrAbove]


class AdminAccessCheckView(AdminBaseAPIView):
    """Verifies staff/admin RBAC access and returns role capabilities."""

    def get(self, request):
        user = request.user
        return Response(
            {
                "authorized": True,
                "role": user.role,
                "can_manage_cms": IsAdminOrAbove().has_permission(request, self),
                "can_manage_roles": IsSuperAdmin().has_permission(request, self),
                "capabilities": build_role_capabilities(user),
            }
        )


class AdminLoginView(APIView):
    """
    Separate authentication endpoint exclusively for `admin-dashboard/`.
    Rejects `CUSTOMER` accounts with 403 Forbidden even when credentials match.
    """

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_scope = "admin_auth"

    def post(self, request):
        email = (request.data.get("email") or "").strip().lower()
        password = request.data.get("password") or ""
        if not email or not password:
            raise InvalidAdminCredentials("Email and password are required.")

        candidate = User.objects.filter(email__iexact=email).first()
        if candidate and not candidate.is_active and candidate.check_password(password):
            raise PermissionDenied("This administrator account has been deactivated.")

        user = authenticate(request, username=email, password=password)
        if user is None:
            raise InvalidAdminCredentials()

        if not user.is_admin_portal_user:
            raise PermissionDenied(
                "Access denied. Customer accounts are strictly prohibited from accessing the administration portal."
            )

        session, raw_token = create_admin_session(user, request=request)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login", "updated_at"])

        record_admin_action(
            request,
            actor_override=user,
            action=AdminActivityLog.Action.ADMIN_LOGIN,
            target_module="AUTH",
            target_id=str(user.id),
            summary=f"Administrator {user.email} ({user.role}) signed in to Admin Dashboard.",
        )

        return Response(
            {
                "success": True,
                "admin_token": raw_token,
                "expires_at": session.expires_at.isoformat(),
                "user": AdminOperatorSerializer(user).data,
                "capabilities": build_role_capabilities(user),
            },
            status=status.HTTP_200_OK,
        )


class AdminMeView(AdminBaseAPIView):
    """Validates active AdminSession and returns operator details + capabilities."""

    def get(self, request):
        return Response(
            {
                "user": AdminOperatorSerializer(request.user).data,
                "capabilities": build_role_capabilities(request.user),
            }
        )


class AdminLogoutView(AdminBaseAPIView):
    """Revokes the active AdminSession server-side immediately."""

    def post(self, request):
        admin_session = getattr(request, "admin_session", None)
        if admin_session and admin_session.revoked_at is None:
            admin_session.revoked_at = timezone.now()
            admin_session.save(update_fields=["revoked_at", "updated_at"])

        record_admin_action(
            request,
            action=AdminActivityLog.Action.ADMIN_LOGOUT,
            target_module="AUTH",
            target_id=str(request.user.id),
            summary=f"Administrator {request.user.email} signed out.",
        )
        return Response({"success": True, "message": "Administrator session revoked."})


class AdminDashboardOverviewView(AdminBaseAPIView):
    """Executive KPIs, 14-day revenue chart series, recent orders, and top sellers."""

    def get(self, request):
        return Response(build_dashboard_overview_metrics())
