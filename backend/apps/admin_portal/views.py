"""Admin Portal access verification & future dashboard views."""
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsAdminOrAbove, IsStaffOrAbove, IsSuperAdmin


class AdminAccessCheckView(APIView):
    """Verifies staff/admin RBAC access for the Custom Administration Dashboard."""

    permission_classes = [IsStaffOrAbove]

    def get(self, request):
        user = request.user
        return Response(
            {
                "authorized": True,
                "role": user.role,
                "can_manage_cms": IsAdminOrAbove().has_permission(request, self),
                "can_manage_roles": IsSuperAdmin().has_permission(request, self),
            }
        )
