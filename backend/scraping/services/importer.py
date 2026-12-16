import hashlib
import json
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from scholarships.admin_import import BOOLEAN_FIELDS, LOOKUPS, NUMBER_FIELDS, TEXT_FIELDS
from scholarships.models import Scholarship
from scraping.models import ScrapedScholarship
from .normalizer import check_url, clean, normalize

ALLOWED = {
    *TEXT_FIELDS, *NUMBER_FIELDS, *BOOLEAN_FIELDS, *LOOKUPS, "required_documents",
    "year_of_study", "source_url", "external_id", "eligibility_text", "benefits",
    "application_procedure", "status",
}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def canonical(url):
    if not isinstance(url, str) or len(url) > 2048:
        raise ValidationError("Invalid source URL")
    check_url(url)
    parts = urlsplit(url)
    if parts.username is not None:
        raise ValidationError("Credentials in URL")
    host = parts.netloc.lower()
    if parts.port == {"https": 443, "http": 80}.get(parts.scheme):
        host = host.rsplit(":", 1)[0]
    return parts._replace(netloc=host, path=parts.path.rstrip("/"), fragment="").geturl()


@transaction.atomic
def stage(source, raw, dry_run=False):
    if not isinstance(raw, dict) or raw.keys() - ALLOWED:
        raise ValidationError("Expected an object with supported scholarship fields")
    url = canonical(raw.get("source_url"))
    external = raw.get("external_id") or None
    if external and (not isinstance(external, str) or len(external) > 180 or not external.strip()):
        raise ValidationError("Invalid external identifier")
    key = digest(url)
    query = Q(url_hash=key)
    if external:
        query |= Q(source=source, external_id=external)
    rows = ScrapedScholarship.objects.filter(query)
    if not dry_run:
        rows = rows.select_for_update()
    matches = list(rows)
    if len(matches) > 1:
        raise ValidationError("Conflicting URL and identifier")
    row = matches[0] if matches else ScrapedScholarship(source=source)
    if row.source != source or (row.external_id and external and row.external_id != external):
        raise ValidationError("Source or edition conflict")
    raw = dict(raw, source_url=url)
    fingerprint = digest(raw)
    if fingerprint == row.content_hash:
        if not dry_run:
            ScrapedScholarship.objects.filter(pk=row.pk).update(last_scraped=timezone.now())
        return "skipped", bool(row.warnings)
    data, warnings = normalize(raw, url)
    row.name, row.provider = data.get("name", ""), data.get("provider", "")
    row.identity_hash = digest([row.name.casefold(), row.provider.casefold()])
    if row.name and row.provider and (
        ScrapedScholarship.objects.filter(identity_hash=row.identity_hash).exclude(pk=row.pk).exists()
        or Scholarship.objects.filter(name__iexact=row.name, provider__iexact=row.provider)
        .exclude(pk=row.published_id).exists()
    ):
        warnings.append("Possible duplicate. Verify edition and provider.")
    action = "updated" if row.pk else "created"
    if row.pk:
        row.revision += 1
        row.notes = ""
    row.source_url, row.url_hash = url, key
    row.external_id = external or row.external_id
    row.raw_data, row.normalized_data, row.warnings = raw, data, warnings
    row.content_hash = fingerprint
    row.status = row.Status.PENDING
    row.reviewed_at = row.reviewed_by = None
    if not dry_run:
        row.save()
    return action, bool(warnings)
