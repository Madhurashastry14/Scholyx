from django.urls import path

from .views import (
    NaturalSearchView,
    ScholarshipDetailView,
    ScholarshipFilterOptionsView,
    ScholarshipListView,
)


urlpatterns = [
    path("scholarships/nlp-search/", NaturalSearchView.as_view(), name="scholarship-nlp-search"),
    path(
        "scholarships/",
        ScholarshipListView.as_view(),
        name="scholarship-list",
    ),
    path(
        "scholarships/filter-options/",
        ScholarshipFilterOptionsView.as_view(),
        name="scholarship-filter-options",
    ),
    path(
        "scholarships/<int:pk>/",
        ScholarshipDetailView.as_view(),
        name="scholarship-detail",
    ),
]
