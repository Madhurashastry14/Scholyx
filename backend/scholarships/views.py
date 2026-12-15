from django.core.paginator import EmptyPage, Paginator
from django.db.models import Q
from rest_framework import generics
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from . import schema
from .embeddings import rank
from .models import Category, Course, Scholarship, State, study_year_filter
from .nlp import Clarify, Parsed, Unavailable, parse
from .search import candidates
from .serializers import (
    NaturalSearchSerializer,
    ScholarshipListSerializer,
    ScholarshipQuerySerializer,
    ScholarshipSerializer,
)


class ScholarshipPagination(PageNumberPagination):
    page_size = 9
    page_size_query_param = "page_size"
    max_page_size = 30


@schema.listing
class ScholarshipListView(generics.ListAPIView):
    serializer_class = ScholarshipListSerializer
    permission_classes = [AllowAny]
    pagination_class = ScholarshipPagination

    def get_queryset(self):
        query_serializer = ScholarshipQuerySerializer(
            data=self.request.query_params
        )
        query_serializer.is_valid(raise_exception=True)
        filters = query_serializer.validated_data

        return listing(filters)


def keyword_matches(search):
    return Q(name__icontains=search) | Q(provider__icontains=search) | Q(description__icontains=search)


def listing(filters):
    scholarships = Scholarship.objects.filter(
        status=Scholarship.Status.ACTIVE
    )

    search = filters.get("search")
    if search:
        scholarships = scholarships.filter(keyword_matches(search))

    amount = filters.get("amount")
    if amount is not None:
        scholarships = scholarships.filter(amount=amount)

    min_amount = filters.get("min_amount")
    if min_amount is not None:
        scholarships = scholarships.filter(amount__gte=min_amount)

    deadline_before = filters.get("deadline_before")
    if deadline_before is not None:
        # A cutoff only matches scholarships with a dated deadline.
        scholarships = scholarships.filter(deadline__lte=deadline_before)

    for field_name in ("course", "branch", "category", "state", "district"):
        value = filters.get(field_name)
        if value is not None:
            scholarships = scholarships.filter(
                Q(**{f"{field_name}__code__iexact": value})
                | Q(**{f"{field_name}__name__iexact": value})
            )

    gender = filters.get("gender")
    if gender is not None:
        scholarships = scholarships.filter(gender=gender)

    year_of_study = filters.get("year_of_study")
    if year_of_study is not None:
        scholarships = scholarships.filter(study_year_filter(year_of_study))

    return scholarships.distinct().prefetch_related(
        "category",
        "state",
        "district",
        "course",
        "branch",
        "required_documents",
    )


@schema.retrieve
class ScholarshipDetailView(generics.RetrieveAPIView):
    serializer_class = ScholarshipSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        return (
            Scholarship.objects.filter(status=Scholarship.Status.ACTIVE)
            .prefetch_related(
                "category",
                "state",
                "district",
                "course",
                "branch",
                "required_documents",
            )
        )


OPTION_MODELS = {
    "categories": Category,
    "states": State,
    "courses": Course,
}


def serialize_options(model):
    options = []
    seen_labels = set()
    queryset = model.objects.filter(
        scholarships__status=Scholarship.Status.ACTIVE
    ).distinct()

    for option in sorted(
        queryset,
        key=lambda item: (item.name.lower(), item.code is None),
    ):
        label_key = option.name.strip().lower()
        if label_key in seen_labels:
            continue
        seen_labels.add(label_key)
        options.append({"value": option.code or option.name, "label": option.name})

    return options


class ScholarshipFilterOptionsView(APIView):
    permission_classes = [AllowAny]

    @schema.options
    def get(self, request):
        return Response(
            {
                key: serialize_options(model)
                for key, model in OPTION_MODELS.items()
            }
        )


class SearchThrottle(UserRateThrottle):
    scope = "natural_search"
    rate = "30/min"


def search_results(data, manual, warnings):
    query = data["query"]
    base = listing(manual)
    automatic = data["automatic"]
    literal = None
    if automatic:
        term = query.strip()
        literal = base.filter(keyword_matches(term)).order_by(*Scholarship._meta.ordering, "pk")
        # Complete titles may contain dates and numbers that resemble constraints.
        if literal.filter(Q(name__iexact=term) | Q(provider__iexact=term)).exists():
            return Parsed(query), literal, "keyword"
    try:
        parsed = parse(query)
    except Unavailable:
        if automatic and all(word.isalpha() for word in term.split()) and literal.exists():
            warnings.append("Natural language unavailable. Showing literal keyword matches.")
            return Parsed(query), literal, "keyword"
        raise
    if automatic and not parsed.filters and not parsed.attributes and literal.exists():
        return parsed, literal, "keyword"
    rows = candidates(base, parsed, manual, warnings)
    if not rows:
        warnings.append("No scholarships match all conditions.")
    rows, mode = rank(rows, parsed.semantic_query, warnings)
    return parsed, rows, mode


class NaturalSearchView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [SearchThrottle]

    @schema.natural
    def post(self, request):
        serializer = NaturalSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        manual = data.get("filters", {})
        warnings = []
        try:
            parsed, rows, mode = search_results(data, manual, warnings)
        except Clarify as exc:
            return Response({"query": [str(exc)]}, status=400)
        except Unavailable:
            return Response({"detail": "Natural language unavailable. Use keyword search."}, status=503)
        paginator = Paginator(rows, data["page_size"])
        try:
            page = paginator.page(data["page"])
        except EmptyPage:
            return Response({"detail": "Invalid page."}, status=404)
        return Response({
            "query": parsed.original_query,
            "search_mode": mode,
            "interpreted_filters": {**parsed.filters, **parsed.labels},
            "student_attributes": parsed.attributes,
            "warnings": warnings,
            "count": paginator.count,
            "next": page.next_page_number() if page.has_next() else None,
            "previous": page.previous_page_number() if page.has_previous() else None,
            "results": ScholarshipListSerializer(page.object_list, many=True).data,
        }, headers={"Cache-Control": "no-store"})
