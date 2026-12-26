"""Role-Based Access Control (RBAC) permission classes for DRF."""
from rest_framework.permissions import BasePermission


STAFF_ROLES = {"STAFF", "ADMIN", "SUPER_ADMIN"}
ADMIN_ROLES = {"ADMIN", "SUPER_ADMIN"}


class IsActiveAuthenticated(BasePermission):
    """Requires an authenticated and active user session."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)


class IsStaffOrAbove(BasePermission):
    """Allows STAFF, ADMIN, or SUPER_ADMIN roles. Strictly blocks CUSTOMER role."""

    message = "Administrative staff privileges are required to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        return bool(getattr(user, "role", None) in STAFF_ROLES or user.is_superuser)


class IsAdminOrAbove(BasePermission):
    """Allows ADMIN or SUPER_ADMIN roles only."""

    message = "Administrator privileges are required to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        return bool(getattr(user, "role", None) in ADMIN_ROLES or user.is_superuser)


class IsSuperAdmin(BasePermission):
    """Allows SUPER_ADMIN role only."""

    message = "Super Administrator privileges are required to perform this action."

    def has_permission(self, request, view) -> bool:
        user = request.user
        if not (user and user.is_authenticated and user.is_active):
            return False
        return bool(getattr(user, "role", None) == "SUPER_ADMIN" or user.is_superuser)


class IsOwnerOrStaff(BasePermission):
    """Allows resource owners or administrative staff."""

    def has_permission(self, request, view) -> bool:
        user = request.user
        return bool(user and user.is_authenticated and user.is_active)

    def has_object_permission(self, request, view, obj) -> bool:
        user = request.user
        if getattr(user, "role", None) in STAFF_ROLES or user.is_superuser:
            return True
        owner_id = getattr(obj, "user_id", None)
        return owner_id == user.id
