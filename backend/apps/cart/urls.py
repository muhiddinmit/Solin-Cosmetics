from django.urls import path

from .views import (
    CartCouponApplyView,
    CartCouponRemoveView,
    CartDetailView,
    CartItemAddView,
    CartItemDetailView,
)

app_name = "cart"

urlpatterns = [
    path("", CartDetailView.as_view(), name="detail"),
    path("items/", CartItemAddView.as_view(), name="add-item"),
    path("items/<uuid:item_id>/", CartItemDetailView.as_view(), name="item-detail"),
    path("coupon/apply/", CartCouponApplyView.as_view(), name="coupon-apply"),
    path("coupon/", CartCouponRemoveView.as_view(), name="coupon-remove"),
]
