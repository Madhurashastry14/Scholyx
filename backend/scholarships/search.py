from datetime import date

from django.db.models import Q

from accounts.models import StudentProfile
from eligibility.services import evaluate_eligibility

from .models import study_year_filter
from .nlp import Clarify, FIELDS, OPS
from .serializers import ScholarshipQuerySerializer


def check_bounds(conditions):
    lower, upper = [], []
    for op, value in conditions:
        if op in ("gte", "gt", "exact", "range"):
            lower.append((value[0] if op == "range" else value, op == "gt"))
        if op in ("lte", "lt", "exact", "range"):
            upper.append((value[1] if op == "range" else value, op != "lt"))
    if not lower or not upper:
        return
    low, exclusive = max(lower)
    high, inclusive = min(upper)
    if low > high or (low == high and (exclusive or not inclusive)):
        raise Clarify("Conflicting limits. Check your query and manual filters.")


def candidates(queryset, parsed, manual, warnings):
    for key, value in parsed.filters.items():
        if key in ScholarshipQuerySerializer.option_models:
            if key in manual and manual[key].lower() not in (value.lower(), parsed.labels[key].lower()):
                raise Clarify(f"Clear the conflicting {key} filter.")
            queryset = queryset.filter(
                Q(**{f"{key}__code__iexact": value}) |
                Q(**{f"{key}__name__iexact": value}) |
                Q(**{f"{key}__isnull": True})
            )
        elif key in ("pwd", "minority", "gender", "year_of_study"):
            if key in manual and manual[key] != value:
                raise Clarify(f"Clear the conflicting {key} filter.")
            condition = Q(**{f"{key}__isnull": True})
            if key == "year_of_study":
                condition |= study_year_filter(value) | study_year_filter("any") | Q(year_of_study=[])
            else:
                condition |= Q(**{key: value})
                if key == "gender":
                    condition |= Q(gender="any")
            queryset = queryset.filter(condition)
        elif key == "provider":
            queryset = queryset.filter(provider__iexact=value)
        elif key in (*FIELDS.values(), "minimum_age", "maximum_age", "deadline"):
            conditions = value.copy()
            for param, field, op in (("min_amount", "amount", "gte"), ("amount", "amount", "exact"),
                                     ("deadline_before", "deadline", "lte")):
                if key == field and param in manual:
                    conditions.append((op, manual[param]))
            check_bounds(conditions)
            for op, bound in value:
                if op not in OPS.values():
                    raise Clarify("Invalid comparison.")
                queryset = queryset.filter(**{f"{key}__{op}": bound})
        else:
            raise Clarify("Unsupported constraint.")

    rows = queryset.select_related("embedding").order_by(*queryset.model._meta.ordering, "pk")
    if not parsed.attributes:
        return list(rows)
    student = StudentProfile()
    for key, value in parsed.attributes.items():
        if key == "age":
            student.date_of_birth = date(date.today().year - int(value), 1, 1)
        else:
            setattr(student, key, value)
    warnings.append("Only reported attributes were checked. Confirm full eligibility separately.")
    return [s for s in rows if evaluate_eligibility(s, student)["overall_status"] != "ineligible"]
