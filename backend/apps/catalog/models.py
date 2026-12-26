"""Normalized catalog, taxonomy, variant, inventory, and wishlist models."""
from __future__ import annotations

from decimal import Decimal
from django.conf import settings
from django.db import models, transaction
from django.db.models import F, Q
from django.utils.text import slugify

from apps.common.models import TimeStampedUUIDModel


def _unique_slug(model_cls, base_text: str, instance_pk=None, max_len: int = 160) -> str:
    base = slugify(base_text, allow_unicode=False)[: max_len - 10] or "item"
    candidate = base
    counter = 2
    qs = model_cls.objects.all()
    if instance_pk:
        qs = qs.exclude(pk=instance_pk)
    while qs.filter(slug=candidate).exists():
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


class Category(TimeStampedUUIDModel):
    """Hierarchical product category supporting main categories and subcategories."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=160, unique=True, db_index=True)
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="subcategories",
    )
    description = models.TextField(blank=True)
    image_url = models.URLField(max_length=500, blank=True)
    image_public_id = models.CharField(max_length=255, blank=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False)

    class Meta:
        db_table = "catalog_category"
        verbose_name_plural = "Categories"
        ordering = ["display_order", "name"]
        constraints = [
            models.CheckConstraint(
                condition=~Q(id=F("parent_id")),
                name="chk_category_no_self_parent",
            ),
        ]
        indexes = [
            models.Index(
                fields=["parent", "is_active", "display_order"],
                name="idx_cat_parent_active_ord",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.parent.name} > {self.name}" if self.parent_id else self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            base = f"{self.parent.name}-{self.name}" if self.parent_id else self.name
            self.slug = _unique_slug(Category, base, self.pk)
        super().save(*args, **kwargs)


class Brand(TimeStampedUUIDModel):
    """Cosmetics brand entity."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=160, unique=True, db_index=True)
    logo_url = models.URLField(max_length=500, blank=True)
    logo_public_id = models.CharField(max_length=255, blank=True)
    origin_country = models.CharField(max_length=80, default="South Korea")
    story = models.TextField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False)

    class Meta:
        db_table = "catalog_brand"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = _unique_slug(Brand, self.name, self.pk)
        super().save(*args, **kwargs)


class Ingredient(TimeStampedUUIDModel):
    """Normalized active ingredient taxonomy for catalog filtering & AI RAG."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=160, unique=True, db_index=True)
    inci_name = models.CharField(max_length=180, blank=True)
    description = models.TextField(blank=True)
    function_summary = models.CharField(max_length=255, blank=True)
    is_featured_filter = models.BooleanField(default=True)

    class Meta:
        db_table = "catalog_ingredient"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = _unique_slug(Ingredient, self.name, self.pk)
        super().save(*args, **kwargs)


class ProductBenefit(TimeStampedUUIDModel):
    """Normalized beauty benefit tag (e.g. Hydrating, Barrier Repair, Brightening)."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=140, unique=True, db_index=True)
    description = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "catalog_product_benefit"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = _unique_slug(ProductBenefit, self.name, self.pk, max_len=140)
        super().save(*args, **kwargs)


class Product(TimeStampedUUIDModel):
    """Core cosmetics product entity."""

    class RoutineStep(models.TextChoices):
        CLEANSER = "CLEANSER", "Cleanser"
        TONER = "TONER", "Toner & Mist"
        ESSENCE_SERUM = "ESSENCE_SERUM", "Essence & Serum"
        MOISTURIZER = "MOISTURIZER", "Moisturizer & Cream"
        EYE_CARE = "EYE_CARE", "Eye Care"
        SUNSCREEN = "SUNSCREEN", "Sun Protection"
        MASK_EXFOLIATOR = "MASK_EXFOLIATOR", "Mask & Exfoliator"
        BODY_CARE = "BODY_CARE", "Body Care"
        MAKEUP = "MAKEUP", "Makeup"
        HAIR_CLEANSER = "HAIR_CLEANSER", "Shampoo & Scalp"
        HAIR_TREATMENT = "HAIR_TREATMENT", "Conditioner & Hair Treatment"
        SUPPLEMENT = "SUPPLEMENT", "Collagen & Inner Beauty"

    sku_prefix = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=220, db_index=True)
    slug = models.SlugField(max_length=250, unique=True, db_index=True)
    brand = models.ForeignKey(
        Brand,
        on_delete=models.PROTECT,
        related_name="products",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="products",
    )

    short_description = models.CharField(max_length=360, blank=True)
    description = models.TextField()
    full_ingredients_text = models.TextField(blank=True)
    key_ingredients = models.ManyToManyField(
        Ingredient,
        through="ProductIngredient",
        related_name="products",
        blank=True,
    )
    benefits = models.ManyToManyField(
        ProductBenefit,
        related_name="products",
        blank=True,
    )
    usage_instructions = models.TextField(blank=True)

    suitable_skin_types = models.JSONField(default=list, blank=True)
    suitable_hair_types = models.JSONField(default=list, blank=True)
    routine_step = models.CharField(
        max_length=30,
        choices=RoutineStep.choices,
        blank=True,
        db_index=True,
    )

    base_price = models.DecimalField(max_digits=12, decimal_places=2)
    discount_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    currency = models.CharField(max_length=3, default="KRW")

    is_active = models.BooleanField(default=True, db_index=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    is_trending = models.BooleanField(default=False, db_index=True)

    average_rating = models.DecimalField(
        max_digits=3,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    review_count = models.PositiveIntegerField(default=0)
    total_sold = models.PositiveIntegerField(default=0)
    view_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "catalog_product"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(base_price__gt=0),
                name="chk_product_base_price_positive",
            ),
            models.CheckConstraint(
                condition=Q(discount_price__isnull=True)
                | (Q(discount_price__gt=0) & Q(discount_price__lt=F("base_price"))),
                name="chk_product_valid_discount_price",
            ),
        ]
        indexes = [
            models.Index(
                fields=["category", "is_active", "-created_at"],
                name="idx_prod_cat_active_new",
            ),
            models.Index(
                fields=["brand", "is_active"],
                name="idx_prod_brand_active",
            ),
            models.Index(
                fields=["is_active", "-total_sold"],
                name="idx_prod_active_sold",
            ),
            models.Index(
                fields=["is_active", "-average_rating"],
                name="idx_prod_active_rating",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.brand.name} — {self.name}"

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = _unique_slug(Product, self.name, self.pk, max_len=250)
        super().save(*args, **kwargs)

    @property
    def effective_price(self) -> Decimal:
        if self.discount_price is not None and self.discount_price < self.base_price:
            return self.discount_price
        return self.base_price

    @property
    def has_discount(self) -> bool:
        return self.discount_price is not None and self.discount_price < self.base_price

    @property
    def discount_percentage(self) -> int:
        if not self.has_discount or self.base_price <= 0:
            return 0
        pct = ((self.base_price - self.discount_price) / self.base_price) * 100
        return int(round(pct))


class ProductIngredient(TimeStampedUUIDModel):
    """Through model linking Product and key Ingredient with optional concentration."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="product_ingredients",
    )
    ingredient = models.ForeignKey(
        Ingredient,
        on_delete=models.CASCADE,
        related_name="ingredient_products",
    )
    concentration_note = models.CharField(max_length=60, blank=True)
    is_hero_ingredient = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "catalog_product_ingredient"
        ordering = ["display_order", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product", "ingredient"],
                name="uniq_product_ingredient",
            ),
        ]


class ProductVariant(TimeStampedUUIDModel):
    """Purchasable SKU variation (size, shade, volume, or default pack)."""

    class VariantType(models.TextChoices):
        DEFAULT = "DEFAULT", "Standard"
        SIZE = "SIZE", "Size"
        VOLUME = "VOLUME", "Volume"
        SHADE = "SHADE", "Shade / Color"
        PACK = "PACK", "Pack / Set"

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
    )
    sku = models.CharField(max_length=64, unique=True, db_index=True)
    name = models.CharField(max_length=120)
    variant_type = models.CharField(
        max_length=20,
        choices=VariantType.choices,
        default=VariantType.DEFAULT,
    )
    color_hex = models.CharField(max_length=7, blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    discount_price = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    weight_grams = models.PositiveIntegerField(default=0)
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True, db_index=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "catalog_product_variant"
        ordering = ["-is_default", "display_order", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(price__gt=0),
                name="chk_variant_price_positive",
            ),
            models.CheckConstraint(
                condition=Q(discount_price__isnull=True)
                | (Q(discount_price__gt=0) & Q(discount_price__lt=F("price"))),
                name="chk_variant_valid_discount_price",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product.name} ({self.name}) [{self.sku}]"

    @property
    def effective_price(self) -> Decimal:
        if self.discount_price is not None and self.discount_price < self.price:
            return self.discount_price
        return self.price

    def save(self, *args, **kwargs) -> None:
        with transaction.atomic():
            if self.is_default:
                ProductVariant.objects.filter(
                    product_id=self.product_id, is_default=True
                ).exclude(pk=self.pk).update(is_default=False)
            super().save(*args, **kwargs)


class ProductImage(TimeStampedUUIDModel):
    """Product gallery image stored in Cloudinary or local media storage."""

    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images",
    )
    variant = models.ForeignKey(
        ProductVariant,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="images",
    )
    image_url = models.URLField(max_length=500)
    public_id = models.CharField(max_length=255, blank=True)
    alt_text = models.CharField(max_length=220, blank=True)
    is_primary = models.BooleanField(default=False)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "catalog_product_image"
        ordering = ["-is_primary", "display_order", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["product"],
                condition=Q(is_primary=True),
                name="uniq_product_primary_image",
            ),
        ]

    def save(self, *args, **kwargs) -> None:
        with transaction.atomic():
            if self.is_primary:
                ProductImage.objects.filter(
                    product_id=self.product_id, is_primary=True
                ).exclude(pk=self.pk).update(is_primary=False)
            super().save(*args, **kwargs)


class Inventory(TimeStampedUUIDModel):
    """Transactional stock record for a ProductVariant."""

    variant = models.OneToOneField(
        ProductVariant,
        on_delete=models.CASCADE,
        related_name="inventory",
    )
    quantity_on_hand = models.PositiveIntegerField(default=0)
    quantity_reserved = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    allow_backorder = models.BooleanField(default=False)

    class Meta:
        db_table = "catalog_inventory"
        verbose_name_plural = "Inventories"
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_on_hand__gte=F("quantity_reserved")),
                name="chk_inventory_reserved_lte_on_hand",
            ),
        ]

    def __str__(self) -> str:
        return f"Inventory<{self.variant.sku}: avail={self.available_quantity}>"

    @property
    def available_quantity(self) -> int:
        return max(0, self.quantity_on_hand - self.quantity_reserved)

    @property
    def is_in_stock(self) -> bool:
        return self.allow_backorder or self.available_quantity > 0

    @property
    def is_low_stock(self) -> bool:
        return 0 < self.available_quantity <= self.low_stock_threshold


class Wishlist(TimeStampedUUIDModel):
    """Authenticated customer saved product wishlist."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist_items",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="wishlisted_by",
    )
    preferred_variant = models.ForeignKey(
        ProductVariant,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
    )

    class Meta:
        db_table = "catalog_wishlist"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="uniq_user_wishlist_product",
            ),
        ]


class RecentlyViewedProduct(TimeStampedUUIDModel):
    """Tracks customer product browsing history for dashboard & recommendations."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recently_viewed_products",
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="recent_views",
    )
    viewed_at = models.DateTimeField(auto_now=True, db_index=True)

    class Meta:
        db_table = "catalog_recently_viewed"
        ordering = ["-viewed_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "product"],
                name="uniq_user_recently_viewed_product",
            ),
        ]
