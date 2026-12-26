"""
Phase 4 Automated Verification Suite:
- Dynamic Filters Metadata API (/api/v1/catalog/filters-metadata/)
- All 10 Catalog Database Filters (Category, Subcategory, Brand, Price Range,
  Rating, Availability, Skin Type, Hair Type, Ingredients, Benefits)
- All 6 Catalog Sort Modes (price_asc, price_desc, newest, best_selling,
  highest_rated, most_popular) + Pagination without M2M row duplication
- Catalog Search (`q` across name, brand, category, ingredients)
- Individual Product Details API (/api/v1/catalog/products/<slug>/), variations,
  view_count increment, RecentlyViewedProduct tracking, & Review Helpful Voting
- Frontend static gateway serving /catalog.html, /product.html, and /products/<slug>
"""
from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.management import call_command
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.catalog.models import Inventory, Product, RecentlyViewedProduct
from apps.reviews.models import Review


@pytest.mark.django_db
class TestPhase4CatalogFiltersSearchAndSort:
    def setup_method(self):
        self.client = APIClient()
        call_command("seed_sample_products")

    def test_filters_metadata_returns_all_facets_and_sort_options(self):
        resp = self.client.get("/api/v1/catalog/filters-metadata/")
        assert resp.status_code == status.HTTP_200_OK
        data = resp.data
        assert len(data["categories"]) == 5
        assert len(data["brands"]) >= 4
        assert len(data["ingredients"]) >= 8
        assert len(data["benefits"]) >= 8
        assert len(data["skin_types"]) >= 6
        assert len(data["hair_types"]) >= 6
        assert len(data["sort_options"]) == 6
        assert Decimal(data["price_bounds"]["max"]) >= Decimal(data["price_bounds"]["min"])

    def test_all_ten_catalog_database_filters(self):
        # 1. Main Category filter includes child subcategories
        cat_res = self.client.get("/api/v1/catalog/products/?category=face-care")
        assert cat_res.status_code == status.HTTP_200_OK
        assert cat_res.data["count"] == 5

        # 2. Subcategory filter
        sub_res = self.client.get("/api/v1/catalog/products/?subcategory=marine-collagen-peptides")
        assert sub_res.data["count"] == 1
        assert sub_res.data["results"][0]["sku_prefix"] == "SLN-CS-001"

        # 3. Brand filter
        brand_res = self.client.get("/api/v1/catalog/products/?brand=solin-atelier")
        assert brand_res.data["count"] >= 3
        assert all(p["brand"]["slug"] == "solin-atelier" for p in brand_res.data["results"])

        # 4. Price range against effective discounted price
        price_res = self.client.get("/api/v1/catalog/products/?min_price=18000&max_price=26000")
        assert price_res.data["count"] >= 2
        for p in price_res.data["results"]:
            eff = Decimal(p["effective_price"])
            assert Decimal("18000") <= eff <= Decimal("26000")

        # 5. Rating filter
        rating_res = self.client.get("/api/v1/catalog/products/?min_rating=5")
        assert rating_res.data["count"] >= 5
        assert all(Decimal(p["average_rating"]) >= Decimal("5.00") for p in rating_res.data["results"])

        # 6. Availability filter (mark one product out of stock and verify both true & false)
        target_product = Product.objects.get(sku_prefix="SLN-HC-002")
        Inventory.objects.filter(variant__product=target_product).update(
            quantity_on_hand=0, quantity_reserved=0, allow_backorder=False
        )
        out_res = self.client.get("/api/v1/catalog/products/?in_stock=false")
        assert out_res.data["count"] == 1
        assert out_res.data["results"][0]["sku_prefix"] == "SLN-HC-002"

        in_res = self.client.get("/api/v1/catalog/products/?in_stock=true")
        assert in_res.data["count"] == 11
        assert all(p["in_stock"] is True for p in in_res.data["results"])

        # 7. Skin type filter
        skin_res = self.client.get("/api/v1/catalog/products/?skin_type=ACNE_PRONE")
        assert skin_res.data["count"] >= 1
        assert all("ACNE_PRONE" in p["suitable_skin_types"] for p in skin_res.data["results"])

        # 8. Hair type filter
        hair_res = self.client.get("/api/v1/catalog/products/?hair_type=DAMAGED")
        assert hair_res.data["count"] >= 2
        assert all("DAMAGED" in p["suitable_hair_types"] for p in hair_res.data["results"])

        # 9. Ingredients filter
        ing_res = self.client.get("/api/v1/catalog/products/?ingredient=centella-asiatica")
        assert ing_res.data["count"] >= 3

        # 10. Product benefits filter
        ben_res = self.client.get("/api/v1/catalog/products/?benefit=damaged-hair-repair")
        assert ben_res.data["count"] == 1
        assert ben_res.data["results"][0]["sku_prefix"] == "SLN-HC-001"

    def test_all_six_sort_modes_search_and_pagination(self):
        # Price ascending
        asc_res = self.client.get("/api/v1/catalog/products/?sort=price_asc&page_size=20")
        asc_prices = [Decimal(p["effective_price"]) for p in asc_res.data["results"]]
        assert asc_prices == sorted(asc_prices)

        # Price descending
        desc_res = self.client.get("/api/v1/catalog/products/?sort=price_desc&page_size=20")
        desc_prices = [Decimal(p["effective_price"]) for p in desc_res.data["results"]]
        assert desc_prices == sorted(desc_prices, reverse=True)

        # Best selling
        sold_res = self.client.get("/api/v1/catalog/products/?sort=best_selling&page_size=20")
        sold_counts = [p["total_sold"] for p in sold_res.data["results"]]
        assert sold_counts == sorted(sold_counts, reverse=True)

        # Highest rated, Newest, Most popular execute cleanly
        for mode in ("highest_rated", "newest", "most_popular"):
            r = self.client.get(f"/api/v1/catalog/products/?sort={mode}")
            assert r.status_code == status.HTTP_200_OK
            assert r.data["count"] == 12

        # Search query `q`
        q_res = self.client.get("/api/v1/catalog/products/?q=Bakuchiol")
        assert q_res.data["count"] == 1
        assert q_res.data["results"][0]["sku_prefix"] == "SLN-FC-005"

        # Pagination
        p1 = self.client.get("/api/v1/catalog/products/?page=1&page_size=5&sort=price_asc")
        p2 = self.client.get("/api/v1/catalog/products/?page=2&page_size=5&sort=price_asc")
        assert p1.data["count"] == 12
        assert p1.data["total_pages"] == 3
        assert len(p1.data["results"]) == 5
        assert len(p2.data["results"]) == 5
        p1_ids = {item["id"] for item in p1.data["results"]}
        p2_ids = {item["id"] for item in p2.data["results"]}
        assert p1_ids.isdisjoint(p2_ids)


@pytest.mark.django_db
class TestPhase4ProductDetailsAndReviewsHelpful:
    def setup_method(self):
        self.client = APIClient()
        call_command("seed_sample_products")

    def test_product_detail_returns_gallery_variants_ingredients_reviews_and_tracks_recent_view(
        self,
    ):
        product = Product.objects.get(sku_prefix="SLN-FC-001")
        initial_views = product.view_count

        customer = User.objects.create_user(
            email="viewer@solin.com", password="StrongPassword!2026"
        )
        self.client.force_authenticate(user=customer)

        resp = self.client.get(f"/api/v1/catalog/products/{product.slug}/")
        assert resp.status_code == status.HTTP_200_OK
        detail = resp.data["product"]

        assert detail["name"] == "Centella & Ceramide Barrier Recovery Cream"
        assert len(detail["images"]) == 2
        assert len(detail["variants"]) == 2
        assert len(detail["hero_ingredients"]) == 3
        assert "Ceramide NP" in detail["full_ingredients_text"]
        assert len(detail["benefits"]) == 3
        assert detail["usage_instructions"] != ""
        assert len(resp.data["related_products"]) == 4

        # View count incremented & RecentlyViewedProduct recorded
        product.refresh_from_db()
        assert product.view_count == initial_views + 1
        assert RecentlyViewedProduct.objects.filter(
            user=customer, product=product
        ).exists()

        # Helpful vote toggling on approved review
        review = Review.objects.filter(
            product=product, moderation_status=Review.ModerationStatus.APPROVED
        ).first()
        assert review is not None

        vote_on = self.client.post(f"/api/v1/reviews/{review.id}/helpful/")
        assert vote_on.status_code == status.HTTP_200_OK
        assert vote_on.data["voted_helpful"] is True
        assert vote_on.data["helpful_count"] == 1

        vote_off = self.client.post(f"/api/v1/reviews/{review.id}/helpful/")
        assert vote_off.status_code == status.HTTP_200_OK
        assert vote_off.data["voted_helpful"] is False
        assert vote_off.data["helpful_count"] == 0

    def test_frontend_gateway_serves_catalog_and_product_detail_routes(self):
        product = Product.objects.first()
        assert self.client.get("/catalog.html").status_code == status.HTTP_200_OK
        assert self.client.get("/product.html").status_code == status.HTTP_200_OK
        clean_route = self.client.get(f"/products/{product.slug}")
        assert clean_route.status_code == status.HTTP_200_OK
        html = b"".join(clean_route.streaming_content).decode("utf-8")
        assert "/js/pages/product.js" in html
