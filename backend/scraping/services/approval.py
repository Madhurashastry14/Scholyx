from urllib.parse import urlsplit

from django import forms
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from scholarships.admin import ScholarshipAdminForm
from scholarships.admin_import import MAX_DOCUMENTS, parse_documents
from scholarships.models import RequiredDocument, Scholarship
from scraping.models import ScrapedScholarship
from .normalizer import check_url


class PublicationForm(ScholarshipAdminForm):
    class Meta(ScholarshipAdminForm.Meta):
        exclude = ["status"]

    def clean(self):
        data = super().clean()
        for key in ("official_website", "application_url"):
            if data.get(key):
                check_url(data[key])
                if urlsplit(data[key]).username is not None:
                    self.add_error(key, "Use a public URL without credentials.")
        if data.get("deadline") and data["deadline"] < timezone.localdate():
            raise ValidationError("Verify the deadline. Expired awards cannot be activated.")
        return data


class DocumentForm(forms.ModelForm):
    is_mandatory = forms.BooleanField(required=False, initial=True)

    class Meta:
        model = RequiredDocument
        fields = ("name", "description", "is_mandatory")
        widgets = {"description": forms.Textarea(attrs={"rows": 2})}


Documents = forms.formset_factory(DocumentForm, extra=3, can_delete=True,
                                  max_num=MAX_DOCUMENTS, validate_max=True)


def publication_blocked(row):
    host = (urlsplit(row.source_url).hostname or "").lower().rstrip(".")
    academic = (row.source.casefold() == "buddy4study" or host == "buddy4study.com"
                or host.endswith(".buddy4study.com"))
    return academic and not settings.BUDDY4STUDY_PUBLICATION_AUTHORIZED


def authorize(user):
    if not (user.is_active and user.is_staff and user.has_perms([
        "scraping.change_scrapedscholarship", "scraping.review_scholarship",
    ])):
        raise PermissionDenied


@transaction.atomic
def decide(pk, user, post):
    authorize(user)
    row = ScrapedScholarship.objects.select_for_update().get(pk=pk)
    action = post.get("decision")
    if row.status == row.Status.APPROVED and action == row.Status.APPROVED:
        return row
    if str(row.revision) != post.get("revision") or row.status == row.Status.APPROVED:
        raise ValidationError("This submission has changed. Reload before reviewing.")
    if action not in (row.Status.APPROVED, row.Status.REJECTED, row.Status.NEEDS_CORRECTION):
        raise ValidationError("Choose a review action.")
    row.notes = post.get("notes", "").strip()
    if action == row.Status.APPROVED:
        if publication_blocked(row):
            raise ValidationError("Academic review only. Publication requires documented Buddy4Study authorization.")
        if post.get("verified") != "on" or (row.warnings and not row.notes):
            raise ValidationError("Confirm all criteria and document how warnings were resolved.")
        instance = Scholarship.objects.select_for_update().get(pk=row.published_id) if row.published_id else Scholarship()
        form = PublicationForm(post, instance=instance)
        docs = Documents(post, prefix="docs", initial=row.normalized_data.get("required_documents", []))
        if not form.is_valid() or not docs.is_valid():
            raise ValidationError("Correct the scholarship or document fields below.")
        documents = parse_documents([
            {k: item[k] for k in DocumentForm.Meta.fields}
            for item in docs.cleaned_data if item and not item.get("DELETE")
        ])
        award = form.save(commit=False)
        attribution = f"Source: {row.source} ({row.source_url})"
        if attribution not in award.description:
            award.description += f"\n\n{attribution}"
        if Scholarship.objects.filter(name__iexact=award.name, provider__iexact=award.provider).exclude(pk=award.pk).exists():
            raise ValidationError("Existing scholarship with that provider and name. Verify the edition.")
        award.status = Scholarship.Status.ACTIVE
        award.full_clean()
        award.save()
        form.save_m2m()
        kept = []
        for item in documents:
            doc, _ = award.required_documents.update_or_create(name=item.pop("name"), defaults=item)
            kept.append(doc.pk)
        award.required_documents.exclude(pk__in=kept).delete()
        row.published = award
    row.status, row.reviewed_at, row.reviewed_by = action, timezone.now(), user
    row.revision += 1
    row.save(update_fields=["published", "notes", "status", "reviewed_at", "reviewed_by", "revision"])
    return row
