import json

from django import forms
from django.core.exceptions import ValidationError

from .models import Branch, Category, Course, District, State, validate_study_years

MAX_JSON_BYTES = 64 * 1024
MAX_DOCUMENTS = 30
LOOKUPS = {"category": Category, "state": State, "district": District, "course": Course, "branch": Branch}
TEXT_FIELDS = ("name", "provider", "description", "deadline", "official_website", "application_url", "gender")
NUMBER_FIELDS = (
    "amount", "minimum_percentage", "minimum_cgpa", "maximum_family_income",
    "minimum_age", "maximum_age",
)
BOOLEAN_FIELDS = ("pwd", "minority")
REQUIRED_FIELDS = ("name", "provider", "description", "amount")


def unique_keys(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("The JSON contains a repeated field.")
        values[key] = value
    return values


def reject_constant(value):
    raise ValueError("JSON numbers must be finite.")


def resolve_options(field, model, values):
    if not isinstance(values, list) or len(values) > 100:
        raise ValidationError(f"{field} must be an array of up to 100 option codes or names.")
    ids = []
    for value in values:
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 100:
            raise ValidationError(f"Each {field} option must be a nonempty code or name.")
        value = value.strip()
        matches = list(model.objects.filter(code__iexact=value).values_list("pk", flat=True)[:2])
        if not matches:
            matches = list(model.objects.filter(name__iexact=value).values_list("pk", flat=True)[:2])
        if len(matches) != 1:
            raise ValidationError(f'Unknown or ambiguous {field} option "{value}". Use its exact catalog code.')
        ids.append(matches[0])
    return list(dict.fromkeys(ids))


def parse_documents(values):
    if not isinstance(values, list) or len(values) > MAX_DOCUMENTS:
        raise ValidationError(f"required_documents must be an array of up to {MAX_DOCUMENTS} documents.")
    documents = []
    names = set()
    for value in values:
        if not isinstance(value, dict) or value.keys() - {"id", "name", "description", "is_mandatory"}:
            raise ValidationError("Each document can contain name, description and is_mandatory.")
        name = value.get("name")
        description = value.get("description", "")
        mandatory = value.get("is_mandatory", True)
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 150:
            raise ValidationError("Each document requires a name of at most 150 characters.")
        if not isinstance(description, str) or not isinstance(mandatory, bool):
            raise ValidationError("Document descriptions must be text and is_mandatory must be true or false.")
        name = name.strip()
        if name.casefold() in names:
            raise ValidationError("Required document names must be distinct.")
        names.add(name.casefold())
        documents.append({"name": name, "description": description, "is_mandatory": mandatory})
    return documents


def parse_scholarship_json(content):
    try:
        data = json.loads(content, parse_float=str, parse_constant=reject_constant, object_pairs_hook=unique_keys)
    except json.JSONDecodeError as exc:
        raise ValidationError(f"Invalid JSON at line {exc.lineno}, column {exc.colno}.") from exc
    except RecursionError as exc:
        raise ValidationError("The JSON is nested too deeply.") from exc
    except ValueError as exc:
        raise ValidationError("The JSON contains duplicate fields or invalid numbers.") from exc

    if not isinstance(data, dict):
        raise ValidationError("Import one scholarship as a JSON object.")
    allowed = {*TEXT_FIELDS, *NUMBER_FIELDS, *BOOLEAN_FIELDS, *LOOKUPS, "required_documents", "id", "status", "year_of_study"}
    unexpected = data.keys() - allowed
    if unexpected:
        raise ValidationError(f"Unknown fields: {', '.join(sorted(unexpected))}.")
    missing = [field for field in REQUIRED_FIELDS if data.get(field) in (None, "")]
    if missing:
        raise ValidationError(f"Required fields: {', '.join(missing)}.")

    initial = {}
    for field in TEXT_FIELDS:
        value = data.get(field)
        if value is not None and not isinstance(value, str):
            raise ValidationError(f"{field} must be text.")
        if value is not None:
            initial[field] = value.strip()

    for field in NUMBER_FIELDS:
        value = data.get(field)
        # Django's model form performs date, choice, and numeric range validation on save.
        if value is not None and type(value) not in (str, int):
            raise ValidationError(f"{field} must be a number or text.")
        if value is not None:
            initial[field] = value

    study_years = data.get("year_of_study")
    if study_years is not None:
        if isinstance(study_years, list):
            study_years = [str(year) if type(year) is int else year for year in study_years]
        elif type(study_years) is int:
            study_years = str(study_years)
        validate_study_years(study_years)
        initial["year_of_study"] = study_years

    for field in BOOLEAN_FIELDS:
        if field in data:
            if data[field] is not None and not isinstance(data[field], bool):
                raise ValidationError(f"{field} must be true, false, or null.")
            initial[field] = data[field]
    for field, model in LOOKUPS.items():
        if field in data:
            initial[field] = resolve_options(field, model, data[field])
    return {"scholarship": initial, "documents": parse_documents(data.get("required_documents", []))}


class ScholarshipJSONImportForm(forms.Form):
    json_file = forms.FileField(label="JSON file", required=False)
    json_text = forms.CharField(label="Or paste JSON", required=False, widget=forms.Textarea(attrs={"rows": 16}))

    def clean(self):
        cleaned = super().clean()
        uploaded, pasted = cleaned.get("json_file"), cleaned.get("json_text")
        if bool(uploaded) == bool(pasted):
            raise ValidationError("Upload a JSON file or paste JSON.")
        if uploaded and uploaded.size > MAX_JSON_BYTES:
            raise ValidationError("The JSON file must be 64 KB or smaller.")
        if uploaded:
            try:
                pasted = uploaded.read(MAX_JSON_BYTES + 1).decode("utf-8-sig")
            except UnicodeDecodeError as exc:
                raise ValidationError("Upload a UTF-8 JSON file.") from exc
        if len(pasted.encode("utf-8")) > MAX_JSON_BYTES:
            raise ValidationError("The JSON must be 64 KB or smaller.")
        cleaned["preview"] = parse_scholarship_json(pasted.removeprefix("\ufeff"))
        return cleaned
