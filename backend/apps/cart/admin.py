from django.contrib import admin
from .models import (
    Cart,
    CartItem,
    Coupon,
    CouponUsage,
)

admin.site.register(Coupon)
admin.site.register(CouponUsage)
admin.site.register(Cart)
admin.site.register(CartItem)
