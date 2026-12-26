from django.contrib import admin
from .models import (
    Brand,
    Category,
    Ingredient,
    Inventory,
    Product,
    ProductBenefit,
    ProductImage,
    ProductIngredient,
    ProductVariant,
    RecentlyViewedProduct,
    Wishlist,
)

admin.site.register(Category)
admin.site.register(Brand)
admin.site.register(Ingredient)
admin.site.register(ProductBenefit)
admin.site.register(Product)
admin.site.register(ProductIngredient)
admin.site.register(ProductVariant)
admin.site.register(ProductImage)
admin.site.register(Inventory)
admin.site.register(Wishlist)
admin.site.register(RecentlyViewedProduct)
