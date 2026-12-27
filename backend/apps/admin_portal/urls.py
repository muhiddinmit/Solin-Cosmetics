from django.urls import path

from . import views_auth as auth
from . import views_catalog as cat
from . import views_cms as cms
from . import views_ops as ops

app_name = "admin_portal"

urlpatterns = [
    # Auth (dedicated admin session, separate from storefront)
    path("auth/login/", auth.AdminLoginView.as_view(), name="login"),
    path("auth/me/", auth.AdminMeView.as_view(), name="me"),
    path("auth/logout/", auth.AdminLogoutView.as_view(), name="logout"),
    path("access-check/", auth.AdminAccessCheckView.as_view(), name="access-check"),
    path("analytics/overview/", auth.AdminDashboardOverviewView.as_view(), name="overview"),
    # Catalog
    path("taxonomy/", cat.AdminTaxonomyMetaView.as_view(), name="taxonomy"),
    path("products/", cat.AdminProductListCreateView.as_view(), name="products"),
    path("products/<uuid:product_id>/", cat.AdminProductDetailView.as_view(), name="product"),
    path("products/<uuid:product_id>/images/", cat.AdminProductImageUploadView.as_view(), name="product-images"),
    path("products/<uuid:product_id>/images/<uuid:image_id>/", cat.AdminProductImageDetailView.as_view(), name="product-image"),
    path("products/<uuid:product_id>/variants/", cat.AdminProductVariantCreateView.as_view(), name="variant-create"),
    path("variants/<uuid:variant_id>/", cat.AdminVariantDetailView.as_view(), name="variant"),
    path("categories/", cat.AdminCategoryListCreateView.as_view(), name="categories"),
    path("categories/<uuid:category_id>/", cat.AdminCategoryDetailView.as_view(), name="category"),
    path("brands/", cat.AdminBrandListCreateView.as_view(), name="brands"),
    path("brands/<uuid:brand_id>/", cat.AdminBrandDetailView.as_view(), name="brand"),
    # Orders / customers
    path("orders/", ops.AdminOrderListView.as_view(), name="orders"),
    path("orders/<str:order_number>/", ops.AdminOrderDetailView.as_view(), name="order"),
    path("orders/<str:order_number>/refund/", ops.AdminOrderRefundView.as_view(), name="order-refund"),
    path("customers/", ops.AdminCustomerListView.as_view(), name="customers"),
    path("customers/<uuid:user_id>/", ops.AdminCustomerDetailView.as_view(), name="customer"),
    # Marketing & support
    path("coupons/", ops.AdminCouponListCreateView.as_view(), name="coupons"),
    path("coupons/<uuid:coupon_id>/", ops.AdminCouponDetailView.as_view(), name="coupon"),
    path("inquiries/", ops.AdminInquiryListView.as_view(), name="inquiries"),
    path("inquiries/<uuid:inquiry_id>/", ops.AdminInquiryDetailView.as_view(), name="inquiry"),
    # Reviews
    path("reviews/", ops.AdminReviewListView.as_view(), name="reviews"),
    path("reviews/<uuid:review_id>/moderate/", ops.AdminReviewModerateView.as_view(), name="review-moderate"),
    path("reviews/<uuid:review_id>/", ops.AdminReviewDeleteView.as_view(), name="review-delete"),
    # AI & audit
    path("ai/settings/", ops.AdminAISettingsView.as_view(), name="ai-settings"),
    path("audit-logs/", ops.AdminAuditLogListView.as_view(), name="audit-logs"),
    # CMS
    path("cms/hero/", cms.AdminHeroView.as_view(), name="hero"),
    path("cms/hero/media/", cms.AdminHeroMediaView.as_view(), name="hero-media"),
    path("cms/settings/", cms.AdminWebsiteSettingsView.as_view(), name="cms-settings"),
    path("cms/about/", cms.AdminAboutView.as_view(), name="cms-about"),
    path("cms/banners/", cms.AdminBannerListCreateView.as_view(), name="banners"),
    path("cms/banners/<uuid:banner_id>/", cms.AdminBannerDetailView.as_view(), name="banner"),
]
