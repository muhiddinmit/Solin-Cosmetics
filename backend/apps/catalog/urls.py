from django.urls import path

from .views import (
    CatalogFiltersMetadataView,
    CategoryListView,
    ProductCatalogListView,
    ProductDetailView,
    SearchSuggestionsView,
)

app_name = "catalog"

urlpatterns = [
    path("categories/", CategoryListView.as_view(), name="categories"),
    path("filters-metadata/", CatalogFiltersMetadataView.as_view(), name="filters-metadata"),
    path("products/", ProductCatalogListView.as_view(), name="product-list"),
    path("products/<slug:slug>/", ProductDetailView.as_view(), name="product-detail"),
    path("search/suggestions/", SearchSuggestionsView.as_view(), name="search-suggestions"),
]
