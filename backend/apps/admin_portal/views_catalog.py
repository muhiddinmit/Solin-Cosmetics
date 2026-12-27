"""
Admin Dashboard Catalog Management APIs:
- Product CRUD + Multi-Image Upload/Reorder/Delete + Variant & Inventory Management
- Category & Subcategory CRUD + Category Image Upload/Delete
- Brand CRUD + Ingredient/Benefit lookup
"""
from __future__ import annotations

from decimal import Decimal
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.catalog.models import (
    Brand,
    Category,
    Ingredient,
    Inventory,
    Product,
    ProductBenefit,
    ProductImage,
    ProductIngredient,
    ProductVariant,
)
from apps.common.permissions import IsAdminOrAbove, IsStaffOrAbove
from apps.common.storage import MediaStorageService
from .models import AdminActivityLog
from .serializers import (
    AdminBrandSerializer,
    AdminCategorySerializer,
    AdminProductImageSerializer,
    AdminProductSerializer,
    AdminTaxonomyLookupSerializer,
    AdminVariantSerializer,
)
from .services.audit_service import record_admin_action
from .views_auth import AdminBaseAPIView


class AdminTaxonomyMetaView(AdminBaseAPIView):
    """Supplies categories, brands, ingredients, and benefits for product editor forms."""

    def get(self, request):
        categories = (
            Category.objects.annotate(product_count=Count("products"))
            .select_related("parent")
            .order_by("display_order", "name")
        )
        brands = Brand.objects.annotate(product_count=Count("products")).order_by("name")
        lookup = AdminTaxonomyLookupSerializer({}).data
        return Response(
            {
                "categories": AdminCategorySerializer(categories, many=True).data,
                "brands": AdminBrandSerializer(brands, many=True).data,
                "ingredients": lookup["ingredients"],
                "benefits": lookup["benefits"],
            }
        )


class AdminProductListCreateView(AdminBaseAPIView):
    """Lists all products (including drafts/inactive) or creates a new product with variant & stock."""

    def get(self, request):
        qs = (
            Product.objects.select_related("brand", "category")
            .prefetch_related("images", "variants__inventory", "key_ingredients", "benefits")
            .order_by("-created_at")
        )
        q = (request.query_params.get("q") or "").strip()
        if q:
            qs = qs.filter(
                Q(name__icontains=q)
                | Q(sku_prefix__icontains=q)
                | Q(brand__name__icontains=q)
                | Q(category__name__icontains=q)
            )
        cat_id = (request.query_params.get("category") or "").strip()
        if cat_id:
            qs = qs.filter(Q(category_id=cat_id) | Q(category__parent_id=cat_id))

        active_param = (request.query_params.get("is_active") or "").strip().lower()
        if active_param in {"true", "false"}:
            qs = qs.filter(is_active=(active_param == "true"))

        items = list(qs[:100])
        return Response(
            {
                "count": len(items),
                "results": AdminProductSerializer(items, many=True).data,
            }
        )

    @transaction.atomic
    def post(self, request):
        data = request.data
        serializer = AdminProductSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()

        # Sync key ingredients & benefits if provided
        ing_ids = data.get("ingredient_ids") or []
        if isinstance(ing_ids, list) and ing_ids:
            for idx, ing_id in enumerate(ing_ids):
                ing = Ingredient.objects.filter(pk=ing_id).first()
                if ing:
                    ProductIngredient.objects.update_or_create(
                        product=product,
                        ingredient=ing,
                        defaults={"display_order": idx, "is_hero_ingredient": idx < 3},
                    )

        ben_ids = data.get("benefit_ids") or []
        if isinstance(ben_ids, list):
            product.benefits.set(ProductBenefit.objects.filter(pk__in=ben_ids))

        # Ensure default variant & inventory exist immediately
        variant_name = (data.get("default_variant_name") or "Standard").strip()
        variant_sku = (data.get("default_variant_sku") or f"{product.sku_prefix}-STD").strip()
        initial_stock = max(0, int(data.get("initial_stock", 25)))

        variant = ProductVariant.objects.create(
            product=product,
            sku=variant_sku,
            name=variant_name,
            variant_type=data.get("default_variant_type") or ProductVariant.VariantType.DEFAULT,
            price=product.base_price,
            discount_price=product.discount_price,
            is_default=True,
            is_active=True,
        )
        Inventory.objects.create(
            variant=variant,
            quantity_on_hand=initial_stock,
            low_stock_threshold=max(1, int(data.get("low_stock_threshold", 5))),
        )

        record_admin_action(
            request,
            action=AdminActivityLog.Action.CREATE,
            target_module="PRODUCTS",
            target_id=str(product.id),
            summary=f"Created product '{product.name}' ({product.sku_prefix}) with stock={initial_stock}.",
        )

        product.refresh_from_db()
        return Response(
            {"success": True, "product": AdminProductSerializer(product).data},
            status=status.HTTP_201_CREATED,
        )


class AdminProductDetailView(AdminBaseAPIView):
    """Retrieve, update, or delete/archive an individual product."""

    def get(self, request, product_id):
        product = get_object_or_404(
            Product.objects.select_related("brand", "category").prefetch_related(
                "images", "variants__inventory", "key_ingredients", "benefits"
            ),
            pk=product_id,
        )
        return Response({"product": AdminProductSerializer(product).data})

    @transaction.atomic
    def patch(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        data = request.data
        serializer = AdminProductSerializer(product, data=data, partial=True)
        serializer.is_valid(raise_exception=True)
        product = serializer.save()

        if "ingredient_ids" in data and isinstance(data["ingredient_ids"], list):
            ProductIngredient.objects.filter(product=product).exclude(
                ingredient_id__in=data["ingredient_ids"]
            ).delete()
            for idx, ing_id in enumerate(data["ingredient_ids"]):
                ing = Ingredient.objects.filter(pk=ing_id).first()
                if ing:
                    ProductIngredient.objects.update_or_create(
                        product=product,
                        ingredient=ing,
                        defaults={"display_order": idx, "is_hero_ingredient": idx < 3},
                    )

        if "benefit_ids" in data and isinstance(data["benefit_ids"], list):
            product.benefits.set(ProductBenefit.objects.filter(pk__in=data["benefit_ids"]))

        # Optionally sync default variant pricing & stock when edited from quick form
        default_variant = product.variants.filter(is_default=True).first() or product.variants.first()
        if default_variant:
            if "base_price" in data or "discount_price" in data:
                if data.get("sync_default_variant_price", True):
                    default_variant.price = product.base_price
                    default_variant.discount_price = product.discount_price
                    default_variant.save(
                        update_fields=["price", "discount_price", "updated_at"]
                    )
            if "initial_stock" in data and data["initial_stock"] is not None:
                inv, _ = Inventory.objects.get_or_create(variant=default_variant)
                new_on_hand = max(inv.quantity_reserved, int(data["initial_stock"]))
                inv.quantity_on_hand = new_on_hand
                inv.save(update_fields=["quantity_on_hand", "updated_at"])

        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="PRODUCTS",
            target_id=str(product.id),
            summary=f"Updated product '{product.name}' ({product.sku_prefix}).",
        )
        return Response({"success": True, "product": AdminProductSerializer(product).data})

    @transaction.atomic
    def delete(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        name_snapshot = product.name
        sku_snapshot = product.sku_prefix
        image_public_ids = [img.public_id for img in product.images.all() if img.public_id]

        try:
            product.delete()
            for pub_id in image_public_ids:
                MediaStorageService.delete_media(pub_id, resource_type="image")
            record_admin_action(
                request,
                action=AdminActivityLog.Action.DELETE,
                target_module="PRODUCTS",
                target_id=str(product_id),
                summary=f"Deleted product '{name_snapshot}' ({sku_snapshot}).",
            )
            return Response({"success": True, "deleted": True, "archived": False})
        except ProtectedError:
            # Product is referenced by historical OrderItems — archive safely to preserve order history
            product.is_active = False
            product.save(update_fields=["is_active", "updated_at"])
            product.variants.update(is_active=False)
            record_admin_action(
                request,
                action=AdminActivityLog.Action.STATUS_CHANGE,
                target_module="PRODUCTS",
                target_id=str(product.id),
                summary=f"Archived product '{name_snapshot}' ({sku_snapshot}) due to existing order history.",
            )
            return Response(
                {
                    "success": True,
                    "deleted": False,
                    "archived": True,
                    "message": "Product has historical orders and was safely archived (deactivated).",
                }
            )


class AdminProductImageUploadView(AdminBaseAPIView):
    """Uploads one or multiple gallery images for a product."""

    @transaction.atomic
    def post(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        files = request.FILES.getlist("images")
        if not files and "image" in request.FILES:
            files = [request.FILES["image"]]
        if not files:
            raise ValidationError({"images": "Please attach at least one image file."})

        has_primary = product.images.filter(is_primary=True).exists()
        next_order = product.images.count()
        created_images = []

        for idx, file_obj in enumerate(files):
            stored = MediaStorageService.upload_image(file_obj, folder="products")
            is_prim = (not has_primary) and idx == 0
            img = ProductImage.objects.create(
                product=product,
                image_url=stored["url"],
                public_id=stored["public_id"],
                alt_text=request.data.get("alt_text") or product.name,
                is_primary=is_prim,
                display_order=next_order + idx,
            )
            if is_prim:
                has_primary = True
            created_images.append(img)

        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="PRODUCTS",
            target_id=str(product.id),
            summary=f"Uploaded {len(created_images)} image(s) to '{product.name}'.",
        )
        return Response(
            {
                "success": True,
                "images": AdminProductImageSerializer(product.images.all(), many=True).data,
            },
            status=status.HTTP_201_CREATED,
        )


class AdminProductImageDetailView(AdminBaseAPIView):
    """Sets an image as primary or deletes it from the product gallery & storage."""

    @transaction.atomic
    def patch(self, request, product_id, image_id):
        img = get_object_or_404(ProductImage, pk=image_id, product_id=product_id)
        if "is_primary" in request.data:
            img.is_primary = bool(request.data["is_primary"])
        if "display_order" in request.data:
            img.display_order = int(request.data["display_order"])
        if "alt_text" in request.data:
            img.alt_text = str(request.data["alt_text"])[:220]
        img.save()
        return Response(
            {
                "success": True,
                "images": AdminProductImageSerializer(
                    ProductImage.objects.filter(product_id=product_id), many=True
                ).data,
            }
        )

    @transaction.atomic
    def delete(self, request, product_id, image_id):
        img = get_object_or_404(ProductImage, pk=image_id, product_id=product_id)
        was_primary = img.is_primary
        pub_id = img.public_id
        img.delete()
        if pub_id:
            MediaStorageService.delete_media(pub_id, resource_type="image")

        if was_primary:
            replacement = ProductImage.objects.filter(product_id=product_id).first()
            if replacement:
                replacement.is_primary = True
                replacement.save()

        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="PRODUCTS",
            target_id=str(product_id),
            summary=f"Deleted product image {image_id}.",
        )
        return Response(
            {
                "success": True,
                "images": AdminProductImageSerializer(
                    ProductImage.objects.filter(product_id=product_id), many=True
                ).data,
            }
        )


class AdminProductVariantCreateView(AdminBaseAPIView):
    """Creates a new SKU variation and Inventory record for a product."""

    @transaction.atomic
    def post(self, request, product_id):
        product = get_object_or_404(Product, pk=product_id)
        data = request.data
        sku = (data.get("sku") or "").strip()
        name = (data.get("name") or "").strip()
        if not sku or not name:
            raise ValidationError("Both variant SKU and name are required.")
        if ProductVariant.objects.filter(sku__iexact=sku).exists():
            raise ValidationError({"sku": "A variation with this SKU already exists."})

        price = Decimal(str(data.get("price") or product.base_price))
        raw_disc = data.get("discount_price")
        disc = Decimal(str(raw_disc)) if raw_disc not in (None, "") else None

        variant = ProductVariant.objects.create(
            product=product,
            sku=sku,
            name=name,
            variant_type=data.get("variant_type") or ProductVariant.VariantType.DEFAULT,
            color_hex=(data.get("color_hex") or "").strip()[:7],
            price=price,
            discount_price=disc,
            is_default=bool(data.get("is_default", False)),
            is_active=bool(data.get("is_active", True)),
            display_order=int(data.get("display_order", product.variants.count())),
        )
        Inventory.objects.create(
            variant=variant,
            quantity_on_hand=max(0, int(data.get("quantity_on_hand", 0))),
            low_stock_threshold=max(1, int(data.get("low_stock_threshold", 5))),
            allow_backorder=bool(data.get("allow_backorder", False)),
        )

        record_admin_action(
            request,
            action=AdminActivityLog.Action.CREATE,
            target_module="PRODUCTS",
            target_id=str(variant.id),
            summary=f"Added variant '{variant.name}' ({variant.sku}) to '{product.name}'.",
        )
        return Response(
            {"success": True, "variant": AdminVariantSerializer(variant).data},
            status=status.HTTP_201_CREATED,
        )


class AdminVariantDetailView(AdminBaseAPIView):
    """Updates variant pricing/attributes and Inventory stock levels, or deletes a variant."""

    @transaction.atomic
    def patch(self, request, variant_id):
        variant = get_object_or_404(
            ProductVariant.objects.select_related("inventory", "product"),
            pk=variant_id,
        )
        data = request.data
        for field in ("name", "sku", "variant_type", "color_hex", "is_default", "is_active"):
            if field in data:
                setattr(variant, field, data[field])
        if "price" in data and data["price"] not in (None, ""):
            variant.price = Decimal(str(data["price"]))
        if "discount_price" in data:
            raw_d = data["discount_price"]
            variant.discount_price = Decimal(str(raw_d)) if raw_d not in (None, "") else None
        variant.save()

        inv, _ = Inventory.objects.select_for_update().get_or_create(variant=variant)
        if "quantity_on_hand" in data and data["quantity_on_hand"] is not None:
            new_qty = int(data["quantity_on_hand"])
            if new_qty < inv.quantity_reserved:
                raise ValidationError(
                    {
                        "quantity_on_hand": f"Cannot set on-hand stock below currently reserved quantity ({inv.quantity_reserved})."
                    }
                )
            inv.quantity_on_hand = new_qty
        if "low_stock_threshold" in data and data["low_stock_threshold"] is not None:
            inv.low_stock_threshold = max(0, int(data["low_stock_threshold"]))
        if "allow_backorder" in data:
            inv.allow_backorder = bool(data["allow_backorder"])
        inv.save()

        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="PRODUCTS",
            target_id=str(variant.id),
            summary=f"Updated variant '{variant.sku}' (stock={inv.quantity_on_hand}).",
        )
        variant.refresh_from_db()
        return Response({"success": True, "variant": AdminVariantSerializer(variant).data})

    @transaction.atomic
    def delete(self, request, variant_id):
        variant = get_object_or_404(ProductVariant, pk=variant_id)
        if variant.product.variants.count() <= 1:
            raise ValidationError("A product must retain at least one variation.")
        sku = variant.sku
        try:
            variant.delete()
        except ProtectedError:
            variant.is_active = False
            variant.save(update_fields=["is_active", "updated_at"])
            return Response({"success": True, "deleted": False, "deactivated": True})

        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="PRODUCTS",
            target_id=str(variant_id),
            summary=f"Deleted variant '{sku}'.",
        )
        return Response({"success": True, "deleted": True})


class AdminCategoryListCreateView(AdminBaseAPIView):
    """Lists all categories & subcategories or creates a new category (Admin+ for write)."""

    def get_permissions(self):
        if self.request.method == "GET":
            return [IsStaffOrAbove()]
        return [IsAdminOrAbove()]

    def get(self, request):
        cats = (
            Category.objects.select_related("parent")
            .annotate(product_count=Count("products"))
            .order_by("parent__display_order", "display_order", "name")
        )
        return Response({"categories": AdminCategorySerializer(cats, many=True).data})

    @transaction.atomic
    def post(self, request):
        serializer = AdminCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = serializer.save()

        if "image" in request.FILES:
            stored = MediaStorageService.upload_image(request.FILES["image"], folder="categories")
            category.image_url = stored["url"]
            category.image_public_id = stored["public_id"]
            category.save(update_fields=["image_url", "image_public_id", "updated_at"])

        record_admin_action(
            request,
            action=AdminActivityLog.Action.CREATE,
            target_module="CATEGORIES",
            target_id=str(category.id),
            summary=f"Created category '{category.name}'.",
        )
        return Response(
            {"success": True, "category": AdminCategorySerializer(category).data},
            status=status.HTTP_201_CREATED,
        )


class AdminCategoryDetailView(AdminBaseAPIView):
    """Edits or deletes a category / subcategory and manages its uploaded image."""

    permission_classes = [IsAdminOrAbove]

    @transaction.atomic
    def patch(self, request, category_id):
        category = get_object_or_404(Category, pk=category_id)
        serializer = AdminCategorySerializer(category, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        category = serializer.save()

        if request.data.get("remove_image") in {True, "true", "1"} and category.image_public_id:
            MediaStorageService.delete_media(category.image_public_id, resource_type="image")
            category.image_url = ""
            category.image_public_id = ""
            category.save(update_fields=["image_url", "image_public_id", "updated_at"])

        if "image" in request.FILES:
            if category.image_public_id:
                MediaStorageService.delete_media(category.image_public_id, resource_type="image")
            stored = MediaStorageService.upload_image(request.FILES["image"], folder="categories")
            category.image_url = stored["url"]
            category.image_public_id = stored["public_id"]
            category.save(update_fields=["image_url", "image_public_id", "updated_at"])

        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="CATEGORIES",
            target_id=str(category.id),
            summary=f"Updated category '{category.name}'.",
        )
        return Response({"success": True, "category": AdminCategorySerializer(category).data})

    @transaction.atomic
    def delete(self, request, category_id):
        category = get_object_or_404(Category, pk=category_id)
        name = category.name
        pub_id = category.image_public_id
        try:
            category.delete()
        except ProtectedError as exc:
            raise ValidationError(
                "Cannot delete a category that still has assigned products. Reassign or delete those products first."
            ) from exc

        if pub_id:
            MediaStorageService.delete_media(pub_id, resource_type="image")

        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="CATEGORIES",
            target_id=str(category_id),
            summary=f"Deleted category '{name}'.",
        )
        return Response({"success": True, "deleted": True})


class AdminBrandListCreateView(AdminBaseAPIView):
    """Lists or creates cosmetics brands."""

    def get(self, request):
        brands = Brand.objects.annotate(product_count=Count("products")).order_by("name")
        return Response({"brands": AdminBrandSerializer(brands, many=True).data})

    @transaction.atomic
    def post(self, request):
        serializer = AdminBrandSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        brand = serializer.save()
        if "logo" in request.FILES:
            stored = MediaStorageService.upload_image(request.FILES["logo"], folder="brands")
            brand.logo_url = stored["url"]
            brand.logo_public_id = stored["public_id"]
            brand.save(update_fields=["logo_url", "logo_public_id", "updated_at"])

        record_admin_action(
            request,
            action=AdminActivityLog.Action.CREATE,
            target_module="BRANDS",
            target_id=str(brand.id),
            summary=f"Created brand '{brand.name}'.",
        )
        return Response(
            {"success": True, "brand": AdminBrandSerializer(brand).data},
            status=status.HTTP_201_CREATED,
        )


class AdminBrandDetailView(AdminBaseAPIView):
    permission_classes = [IsAdminOrAbove]

    @transaction.atomic
    def patch(self, request, brand_id):
        brand = get_object_or_404(Brand, pk=brand_id)
        serializer = AdminBrandSerializer(brand, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        brand = serializer.save()
        record_admin_action(
            request,
            action=AdminActivityLog.Action.UPDATE,
            target_module="BRANDS",
            target_id=str(brand.id),
            summary=f"Updated brand '{brand.name}'.",
        )
        return Response({"success": True, "brand": AdminBrandSerializer(brand).data})

    @transaction.atomic
    def delete(self, request, brand_id):
        brand = get_object_or_404(Brand, pk=brand_id)
        name = brand.name
        try:
            brand.delete()
        except ProtectedError as exc:
            raise ValidationError(
                "Cannot delete a brand with existing products. Reassign those products first."
            ) from exc
        record_admin_action(
            request,
            action=AdminActivityLog.Action.DELETE,
            target_module="BRANDS",
            target_id=str(brand_id),
            summary=f"Deleted brand '{name}'.",
        )
        return Response({"success": True, "deleted": True})
