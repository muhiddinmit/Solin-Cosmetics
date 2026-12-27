from django.urls import path

from .views import (
    CSRFTokenView,
    ChangePasswordView,
    CurrentUserView,
    ForgotPasswordView,
    LoginView,
    LogoutView,
    RegisterView,
    ResendVerificationEmailView,
    ResetPasswordConfirmView,
    VerifyEmailView,
)
from .views_customer import (
    CustomerAddressDetailView,
    CustomerAddressListCreateView,
    CustomerAvatarView,
    CustomerProfileView,
    CustomerRecentlyViewedView,
    CustomerReviewsDashboardView,
    GoogleOAuthCallbackView,
    GoogleOAuthUrlView,
    KakaoOAuthCallbackView,
    KakaoOAuthUrlView,
    OAuthProvidersStatusView,
)

app_name = "accounts"

urlpatterns = [
    path("csrf/", CSRFTokenView.as_view(), name="csrf"),
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("me/", CurrentUserView.as_view(), name="me"),
    path("email/verify/", VerifyEmailView.as_view(), name="email-verify"),
    path("email/resend/", ResendVerificationEmailView.as_view(), name="email-resend"),
    path("password/forgot/", ForgotPasswordView.as_view(), name="password-forgot"),
    path("password/reset/", ResetPasswordConfirmView.as_view(), name="password-reset"),
    path("password/change/", ChangePasswordView.as_view(), name="password-change"),
    # Official OAuth 2.0 Flows (Google & Kakao)
    path("oauth/providers/", OAuthProvidersStatusView.as_view(), name="oauth-providers"),
    path("oauth/google/url/", GoogleOAuthUrlView.as_view(), name="google-oauth-url"),
    path("oauth/google/callback/", GoogleOAuthCallbackView.as_view(), name="google-oauth-callback"),
    path("oauth/kakao/url/", KakaoOAuthUrlView.as_view(), name="kakao-oauth-url"),
    path("oauth/kakao/callback/", KakaoOAuthCallbackView.as_view(), name="kakao-oauth-callback"),
]

customer_urlpatterns = [
    path("profile/", CustomerProfileView.as_view(), name="customer-profile"),
    path("profile/avatar/", CustomerAvatarView.as_view(), name="customer-avatar"),
    path("addresses/", CustomerAddressListCreateView.as_view(), name="customer-addresses"),
    path(
        "addresses/<uuid:address_id>/",
        CustomerAddressDetailView.as_view(),
        name="customer-address-detail",
    ),
    path(
        "recently-viewed/",
        CustomerRecentlyViewedView.as_view(),
        name="customer-recently-viewed",
    ),
    path("reviews/", CustomerReviewsDashboardView.as_view(), name="customer-reviews"),
]
