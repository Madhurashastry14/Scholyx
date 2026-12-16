import re
from datetime import datetime
from decimal import Decimal
from html import unescape
from urllib.parse import urljoin, urlsplit

from django.core.exceptions import ValidationError
from django.core.validators import URLValidator
from scholarships.admin_import import (
    BOOLEAN_FIELDS, LOOKUPS, NUMBER_FIELDS, TEXT_FIELDS, parse_documents, resolve_options,
)
from scholarships.models import Scholarship, validate_study_years

check_url = URLValidator(schemes=["http", "https"])
ALIASES = {
    "category": {"scheduled caste": "SC", "scheduled tribe": "ST"},
    "course": {"bachelor of engineering": "BE_BTECH"},
}
CRITERIA = (*NUMBER_FIELDS[1:], *BOOLEAN_FIELDS, *LOOKUPS, "gender", "year_of_study")


def clean(value):
    return " ".join(unescape(str(value)).split())


def money(value):
    match = re.fullmatch(
        r"(?:₹|rs\.?|inr)?\s*(\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})"
        r"(\.\d+)?\s*(lakhs?|crores?)?", clean(value).lower()
    )
    if not match:
        raise ValueError
    whole, fraction, unit = match.groups()
    number = Decimal(whole.replace(",", "") + (fraction or ""))
    if len(number.as_tuple().digits) > 20:
        raise ValueError
    scale = {None: 1, "lakh": 100000, "crore": 10000000}
    result = number * scale[unit.rstrip("s") if unit else None]
    return format(result, "f").partition(".")[0] if result == int(result) else str(result)


def date_value(value):
    for pattern in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(clean(value), pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError


def convert(key, value, url):
    items = value if isinstance(value, list) else [value]
    if key in LOOKUPS:
        names = [ALIASES.get(key, {}).get(clean(v).lower(), clean(v)) for v in items]
        return resolve_options(key, LOOKUPS[key], names)
    if key == "year_of_study":
        years = {label.lower(): code for code, label in Scholarship.YearOfStudy.choices}
        result = [years.get(clean(v).lower(), clean(v)) for v in items]
        validate_study_years(result)
        return result
    if key == "required_documents":
        return parse_documents([{"name": clean(v)} if isinstance(v, str) else v for v in items])
    if isinstance(value, (dict, list)):
        raise ValueError
    if key in BOOLEAN_FIELDS:
        return {"true": True, "false": False, "yes": True, "no": False}[clean(value).lower()]
    if key in ("amount", "maximum_family_income"):
        value = money(value)
    elif key == "deadline":
        return date_value(value)
    elif key in ("official_website", "application_url"):
        value = urljoin(url, clean(value))
        check_url(value)
        if urlsplit(value).username is not None:
            raise ValueError
    elif key in NUMBER_FIELDS:
        suffix = {"minimum_percentage": "%", "minimum_cgpa": "cgpa"}.get(key, "")
        value = clean(value).lower().removesuffix(suffix).strip()
        if not re.fullmatch(r"\d+(?:\.\d+)?", value):
            raise ValueError
    elif not isinstance(value, str):
        raise ValueError
    else:
        value = clean(value)
        if key == "gender":
            value = value.lower()
    Scholarship._meta.get_field(key).clean(value, None)
    return value


def normalize(raw, url):
    data, states, warnings = {}, {}, []
    for key in (*TEXT_FIELDS, *NUMBER_FIELDS, *BOOLEAN_FIELDS, *LOOKUPS,
                "year_of_study", "required_documents"):
        value = raw.get(key)
        if value in (None, "", []):
            if key in CRITERIA:
                states[key] = "missing"
            elif key in ("amount", "name", "provider", "description", "deadline"):
                warnings.append(f"Missing {key}")
            continue
        if key in CRITERIA and clean(value).lower() in ("any", "unrestricted"):
            states[key] = "unrestricted"
            continue
        try:
            data[key] = convert(key, value, url)
            if key in CRITERIA:
                states[key] = "extracted"
        except (ValidationError, KeyError, ValueError, TypeError, OverflowError):
            warnings.append(f"Invalid or ambiguous {key}")
            if key in CRITERIA:
                states[key] = "unsupported" if isinstance(value, dict) else "ambiguous"
    missing = [key for key, state in states.items() if state == "missing"]
    if missing:
        warnings.append("Verify missing criteria: " + ", ".join(missing))
    if raw.get("eligibility_text"):
        states["eligibility_text"] = "unsupported"
        warnings.append("Review unstructured eligibility manually")
    if data.get("minimum_age") and data.get("maximum_age") and int(data["minimum_age"]) > int(data["maximum_age"]):
        warnings.append("Minimum age exceeds maximum age")
    if raw.get("status", "active") != "active":
        warnings.append("Check source publication status")
    data["criteria_states"] = states
    return data, warnings
