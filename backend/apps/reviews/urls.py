from django.urls import path

from .views import PublicReviewListView, ReviewHelpfulToggleView

app_name = "reviews"

urlpatterns = [
    path("", PublicReviewListView.as_view(), name="list"),
    path("<uuid:review_id>/helpful/", ReviewHelpfulToggleView.as_view(), name="helpful-toggle"),
]
