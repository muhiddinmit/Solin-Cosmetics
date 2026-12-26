"""REST API views for Authentication, Email Verification, Password Management, and RBAC checks."""
from __future__ import annotations

from django.conf import settings
from django.middleware.csrf import get_token
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.permissions import IsActiveAuthenticated
from .serializers import (
    ChangePasswordSerializer,
    EmailVerifySerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    RegisterSerializer,
    ResetPasswordConfirmSerializer,
    UserSerializer,
)
from .services.auth_service import (
    authenticate_and_login,
    change_authenticated_password,
    confirm_password_reset,
    initiate_password_reset,
    issue_email_verification_token,
    register_customer,
    terminate_session,
    verify_email_with_token,
)


@method_decorator(ensure_csrf_cookie, name="dispatch")
class CSRFTokenView(APIView):
    """Issues a CSRF cookie and returns the token for Vanilla JS fetch requests."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"csrfToken": get_token(request)})


class RegisterView(APIView):
    """Registers a new customer account, sends verification email, and starts session."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = register_customer(
            request,
            email=data["email"],
            password=data["password"],
            first_name=data["first_name"],
            last_name=data.get("last_name", ""),
            phone_number=data.get("phone_number", ""),
            marketing_opt_in=data.get("marketing_opt_in", False),
            remember_me=data.get("remember_me", True),
        )
        return Response(
            {
                "success": True,
                "message": "Account created successfully. Please check your email to verify your address.",
                "user": UserSerializer(user).data,
                "csrfToken": get_token(request),
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticates user via email & password with Remember-Me session support."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = authenticate_and_login(
            request,
            email=data["email"],
            password=data["password"],
            remember_me=data.get("remember_me", False),
        )
        return Response(
            {
                "success": True,
                "message": "Signed in successfully.",
                "user": UserSerializer(user).data,
                "csrfToken": get_token(request),
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Invalidates the server session and clears authentication cookies."""

    permission_classes = [IsActiveAuthenticated]

    def post(self, request):
        terminate_session(request)
        response = Response(
            {"success": True, "message": "Signed out successfully."},
            status=status.HTTP_200_OK,
        )
        response.delete_cookie(settings.SESSION_COOKIE_NAME)
        return response


class CurrentUserView(APIView):
    """Returns the currently authenticated user, role, and beauty profile."""

    permission_classes = [IsActiveAuthenticated]

    def get(self, request):
        return Response({"user": UserSerializer(request.user).data})


class VerifyEmailView(APIView):
    """Verifies a customer's email address from a single-use token."""

    permission_classes = [AllowAny]
    throttle_scope = "auth"

    def post(self, request):
        serializer = EmailVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = verify_email_with_token(serializer.validated_data["token"])
        return Response(
            {
                "success": True,
                "message": "Your email address has been verified.",
                "email": user.email,
            }
        )


class ResendVerificationEmailView(APIView):
    """Resends a fresh verification link to an unverified authenticated account."""

    permission_classes = [IsActiveAuthenticated]
    throttle_scope = "password_reset"

    def post(self, request):
        user = request.user
        if user.is_email_verified:
            return Response(
                {"success": True, "message": "Your email address is already verified."}
            )
        issue_email_verification_token(user)
        return Response(
            {
                "success": True,
                "message": "A new verification link has been sent to your email.",
            }
        )


class ForgotPasswordView(APIView):
    """Dispatches a password-reset link without disclosing email existence."""

    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        initiate_password_reset(serializer.validated_data["email"])
        return Response(
            {
                "success": True,
                "message": "If an account exists for that email, a password reset link has been sent.",
            }
        )


class ResetPasswordConfirmView(APIView):
    """Confirms a password reset token and sets a new password."""

    permission_classes = [AllowAny]
    throttle_scope = "password_reset"

    def post(self, request):
        serializer = ResetPasswordConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        confirm_password_reset(
            uid=data["uid"],
            token=data["token"],
            new_password=data["new_password"],
        )
        return Response(
            {
                "success": True,
                "message": "Your password has been reset. You may now sign in with your new password.",
            }
        )


class ChangePasswordView(APIView):
    """Allows an authenticated user to change their password securely."""

    permission_classes = [IsActiveAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(
            data=request.data,
            context={"user": request.user},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        change_authenticated_password(
            request,
            user=request.user,
            current_password=data["current_password"],
            new_password=data["new_password"],
        )
        return Response(
            {"success": True, "message": "Your password has been updated."}
        )
