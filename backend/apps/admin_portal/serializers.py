"""Serializers for the Custom Administration Dashboard REST API."""
from __future__ import annotations

from decimal import Decimal
from rest_framework import serializers

from apps.accounts.models import Address, User
from apps.ai_assistant.models import AIConfiguration
from apps.cart.models import Coupon
from apps.catalog.models import (
    Brand,
    Category,
    Ingredient,
    Product,
    ProductBenefit,
    ProductImage,
    ProductVariant,
)
from apps.cms.models import (
    AboutPageContent,
    ContactMessage,
    HeroContent,
    NewsletterSubscriber,
    PromotionalBanner,
    WebsiteSettings,
)
from apps.orders.models import Order, OrderItem, OrderStatusHistory
from apps.payments.models import Payment, PaymentTransaction
from apps.reviews.models import Review
from .models import AdminActivityLog


class AdminOperatorSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "phone_number",
            "role",
            "is_active",
            "last_login",
            "date_joined",
        ]


class AdminVariantSerializer(serializers.ModelSerializer):
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    quantity_on_hand = serializers.SerializerMethodField()
    quantity_reserved = serializers.SerializerMethodField()
    available_quantity = serializers.SerializerMethodField()
    low_stock_threshold = serializers.SerializerMethodField()
    allow_backorder = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "sku",
            "name",
            "variant_type",
            "color_hex",
            "price",
            "discount_price",
            "effective_price",
            "weight_grams",
            "is_default",
            "is_active",
            "display_order",
            "quantity_on_hand",
            "quantity_reserved",
            "available_quantity",
            "low_stock_threshold",
            "allow_backorder",
        ]

    def get_quantity_on_hand(self, obj: ProductVariant) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.quantity_on_hand if inv else 0

    def get_quantity_reserved(self, obj: ProductVariant) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.quantity_reserved if inv else 0

    def get_available_quantity(self, obj: ProductVariant) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.available_quantity if inv else 0

    def get_low_stock_threshold(self, obj: ProductVariant) -> int:
        inv = getattr(obj, "inventory", None)
        return inv.low_stock_threshold if inv else 5

    def get_allow_backorder(self, obj: ProductVariant) -> bool:
        inv = getattr(obj, "inventory", None)
        return inv.allow_backorder if inv else False


class AdminProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = [
            "id",
            "variant",
            "image_url",
            "public_id",
            "alt_text",
            "is_primary",
            "display_order",
        ]


class AdminProductSerializer(serializers.ModelSerializer):
    brand_name = serializers.CharField(source="brand.name", read_only=True)
    category_name = serializers.CharField(source="category.name", read_only=True)
    effective_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    images = AdminProductImageSerializer(many=True, read_only=True)
    variants = AdminVariantSerializer(many=True, read_only=True)
    ingredient_ids = serializers.SerializerMethodField()
    benefit_ids = serializers.SerializerMethodField()
    total_available_stock = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = [
            "id",
            "sku_prefix",
            "name",
            "slug",
            "brand",
            "brand_name",
            "category",
            "category_name",
            "short_description",
            "description",
            "full_ingredients_text",
            "usage_instructions",
            "suitable_skin_types",
            "suitable_hair_types",
            "routine_step",
            "base_price",
            "discount_price",
            "effective_price",
            "currency",
            "is_active",
            "is_featured",
            "is_trending",
            "average_rating",
            "review_count",
            "total_sold",
            "view_count",
            "total_available_stock",
            "ingredient_ids",
            "benefit_ids",
            "images",
            "variants",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "slug", "average_rating", "review_count", "created_at", "updated_at"]

    def get_ingredient_ids(self, obj: Product) -> list[str]:
        return [str(i) for i in obj.key_ingredients.values_list("id", flat=True)]

    def get_benefit_ids(self, obj: Product) -> list[str]:
        return [str(b) for b in obj.benefits.values_list("id", flat=True)]

    def get_total_available_stock(self, obj: Product) -> int:
        return sum(
            v.inventory.available_quantity
            for v in obj.variants.all()
            if hasattr(v, "inventory")
        )


class AdminCategorySerializer(serializers.ModelSerializer):
    parent_name = serializers.CharField(source="parent.name", read_only=True, default="")
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "parent",
            "parent_name",
            "description",
            "image_url",
            "image_public_id",
            "display_order",
            "is_active",
            "is_featured",
            "product_count",
            "created_at",
        ]
        read_only_fields = ["id", "image_url", "image_public_id", "created_at"]
        extra_kwargs = {"slug": {"required": False, "allow_blank": True}}


class AdminBrandSerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Brand
        fields = [
            "id",
            "name",
            "slug",
            "logo_url",
            "origin_country",
            "story",
            "is_active",
            "is_featured",
            "product_count",
        ]
        read_only_fields = ["id", "logo_url"]
        extra_kwargs = {"slug": {"required": False, "allow_blank": True}}


class AdminOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product",
            "variant",
            "product_name_snapshot",
            "brand_name_snapshot",
            "variant_name_snapshot",
            "sku_snapshot",
            "thumbnail_url_snapshot",
            "unit_price",
            "discount_unit_price",
            "effective_unit_price",
            "quantity",
            "line_total",
        ]


class AdminPaymentTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = PaymentTransaction
        fields = [
            "id",
            "transaction_type",
            "amount",
            "currency",
            "status",
            "provider_reference",
            "created_at",
        ]


class AdminPaymentSerializer(serializers.ModelSerializer):
    transactions = AdminPaymentTransactionSerializer(many=True, read_only=True)

    class Meta:
        model = Payment
        fields = [
            "id",
            "provider",
            "payment_method_type",
            "provider_order_id",
            "provider_payment_key",
            "method_detail",
            "status",
            "amount",
            "currency",
            "settlement_currency",
            "settlement_amount",
            "refunded_amount",
            "receipt_url",
            "failure_code",
            "failure_message",
            "confirmed_at",
            "transactions",
            "created_at",
        ]


class AdminOrderStatusHistorySerializer(serializers.ModelSerializer):
    changed_by_email = serializers.CharField(
        source="changed_by.email", read_only=True, default="System"
    )

    class Meta:
        model = OrderStatusHistory
        fields = ["id", "from_status", "to_status", "note", "changed_by_email", "created_at"]


class AdminOrderSerializer(serializers.ModelSerializer):
    customer_email = serializers.CharField(source="user.email", read_only=True)
    items = AdminOrderItemSerializer(many=True, read_only=True)
    payments = AdminPaymentSerializer(many=True, read_only=True)
    status_history = AdminOrderStatusHistorySerializer(many=True, read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "user",
            "customer_email",
            "status",
            "payment_status",
            "currency",
            "exchange_rate_uzs_snapshot",
            "subtotal_amount",
            "discount_amount",
            "coupon_code_snapshot",
            "shipping_method",
            "shipping_fee",
            "tax_amount",
            "grand_total",
            "recipient_name",
            "recipient_email",
            "recipient_phone",
            "shipping_address_snapshot",
            "tracking_carrier",
            "tracking_number",
            "customer_note",
            "paid_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "items",
            "payments",
            "status_history",
            "created_at",
            "updated_at",
        ]


class AdminCustomerSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    order_count = serializers.IntegerField(read_only=True, default=0)
    total_spent = serializers.DecimalField(
        max_digits=12, decimal_places=2, read_only=True, default=Decimal("0.00")
    )
    skin_type = serializers.CharField(source="profile.skin_type", read_only=True, default="")
    hair_type = serializers.CharField(source="profile.hair_type", read_only=True, default="")

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "first_name",
            "last_name",
            "full_name",
            "phone_number",
            "role",
            "is_active",
            "is_email_verified",
            "skin_type",
            "hair_type",
            "order_count",
            "total_spent",
            "last_login",
            "date_joined",
        ]


class AdminHeroContentSerializer(serializers.ModelSerializer):
    class Meta:
        model = HeroContent
        fields = [
            "id",
            "eyebrow_text",
            "title",
            "subtitle",
            "media_type",
            "background_image_url",
            "background_image_public_id",
            "background_video_url",
            "background_video_public_id",
            "video_poster_url",
            "overlay_opacity",
            "text_alignment",
            "primary_cta_label",
            "primary_cta_url",
            "secondary_cta_label",
            "secondary_cta_url",
            "is_active",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "background_image_url",
            "background_image_public_id",
            "background_video_url",
            "background_video_public_id",
            "updated_at",
        ]

    def validate_overlay_opacity(self, value: Decimal) -> Decimal:
        if value < Decimal("0.00") or value > Decimal("0.95"):
            raise serializers.ValidationError("Overlay opacity must be between 0.00 and 0.95.")
        return value


class AdminWebsiteSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = WebsiteSettings
        exclude = ["singleton_key"]


class AdminPromotionalBannerSerializer(serializers.ModelSerializer):
    class Meta:
        model = PromotionalBanner
        fields = "__all__"
        read_only_fields = ["id", "created_at", "updated_at"]


class AdminAboutPageSerializer(serializers.ModelSerializer):
    class Meta:
        model = AboutPageContent
        exclude = ["singleton_key", "updated_by"]


class AdminCouponSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = "__all__"
        read_only_fields = ["id", "times_used", "created_at", "updated_at"]


class AdminContactMessageSerializer(serializers.ModelSerializer):
    handled_by_email = serializers.CharField(
        source="handled_by.email", read_only=True, default=""
    )

    class Meta:
        model = ContactMessage
        fields = [
            "id",
            "name",
            "email",
            "subject",
            "message",
            "status",
            "admin_notes",
            "handled_by_email",
            "resolved_at",
            "created_at",
        ]
        read_only_fields = ["id", "name", "email", "subject", "message", "created_at"]


class AdminReviewModerationSerializer(serializers.ModelSerializer):
    customer_email = serializers.CharField(source="user.email", read_only=True)
    customer_name = serializers.CharField(source="user.full_name", read_only=True)
    product_name = serializers.CharField(source="product.name", read_only=True)
    product_slug = serializers.CharField(source="product.slug", read_only=True)

    class Meta:
        model = Review
        fields = [
            "id",
            "product",
            "product_name",
            "product_slug",
            "user",
            "customer_email",
            "customer_name",
            "rating",
            "title",
            "comment",
            "skin_type_context",
            "is_verified_purchase",
            "moderation_status",
            "admin_moderation_note",
            "helpful_count",
            "moderated_at",
            "created_at",
        ]


class AdminAIConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = AIConfiguration
        exclude = ["singleton_key", "updated_by"]


class AdminActivityLogSerializer(serializers.ModelSerializer):
    actor_email = serializers.CharField(source="actor.email", read_only=True)
    actor_name = serializers.CharField(source="actor.full_name", read_only=True)

    class Meta:
        model = AdminActivityLog
        fields = [
            "id",
            "actor_email",
            "actor_name",
            "actor_role_snapshot",
            "action",
            "target_module",
            "target_id",
            "summary",
            "changes_diff",
            "ip_address",
            "created_at",
        ]


class AdminTaxonomyLookupSerializer(serializers.Serializer):
    ingredients = serializers.SerializerMethodField()
    benefits = serializers.SerializerMethodField()

    def get_ingredients(self, _obj):
        return [
            {"id": str(i.id), "name": i.name, "inci_name": i.inci_name}
            for i in Ingredient.objects.order_by("name")
        ]

    def get_benefits(self, _obj):
        return [
            {"id": str(b.id), "name": b.name}
            for b in ProductBenefit.objects.order_by("name")
        ]


class AdminNewsletterSubscriberSerializer(serializers.ModelSerializer):
    class Meta:
        model = NewsletterSubscriber
        fields = ["id", "email", "is_active", "created_at"]


class AdminCustomerAddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = "__all__"
