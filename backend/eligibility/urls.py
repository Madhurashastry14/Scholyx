
from django.urls import path
from .views import (
    catalog_eligibility,
    check_scholarship_eligibility,
    scholarship_eligibility,
)

urlpatterns = [
    path("eligibility/", catalog_eligibility, name="catalog-eligibility"),
    path(
        "eligibility/check",
        check_scholarship_eligibility,
        name="eligibility-check-no-slash",
    ),
    path(
        "eligibility/check/",
        check_scholarship_eligibility,
        name="eligibility-check",
    ),
    path(
        "scholarships/<int:scholarship_id>/eligibility/",
        scholarship_eligibility,
        name="scholarship-eligibility",
    ),
]
