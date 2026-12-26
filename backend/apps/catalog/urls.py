from django.urls import path

from .views import CategoryListView, SearchSuggestionsView

app_name = "catalog"

urlpatterns = [
    path("categories/", CategoryListView.as_view(), name="categories"),
    path("search/suggestions/", SearchSuggestionsView.as_view(), name="search-suggestions"),
]
