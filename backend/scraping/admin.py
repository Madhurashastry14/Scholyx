import json

from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse

from .models import ScrapedScholarship, ScrapingRun
from .services.approval import Documents, PublicationForm, authorize, decide, publication_blocked


class HistoryAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(ScrapingRun)
class RunAdmin(HistoryAdmin):
    list_display = ("source", "started", "completed", "status", "processed", "failed")
    list_filter = ("status", "source", "started")

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(ScrapedScholarship)
class SubmissionAdmin(HistoryAdmin):
    list_display = ("name", "provider", "source", "status", "last_scraped", "published")
    list_filter = ("status", "source", "last_scraped")
    search_fields = ("name", "provider", "source_url", "external_id")
    actions = None

    def change_view(self, request, object_id, form_url="", extra_context=None):
        authorize(request.user)
        row = get_object_or_404(self.get_queryset(request), pk=object_id)
        data = row.normalized_data
        post = request.POST if request.method == "POST" else None
        if post is not None:
            try:
                decide(row.pk, request.user, post)
            except ValidationError as exc:
                self.message_user(request, " ".join(exc.messages), messages.ERROR)
            except IntegrityError:
                self.message_user(request, "Check for duplicate documents or conflicting records.", messages.ERROR)
            else:
                self.message_user(request, "Review recorded.")
                return redirect("admin:scraping_scrapedscholarship_changelist")
        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta, "title": f"Review {row}", "row": row,
            "publication_blocked": publication_blocked(row),
            "raw": json.dumps(row.raw_data, indent=2, ensure_ascii=False),
            "normalized": json.dumps(data, indent=2, ensure_ascii=False),
            "award": PublicationForm(post, initial=data),
            "docs": Documents(post, prefix="docs", initial=data.get("required_documents", [])),
        }
        return TemplateResponse(request, "admin/scraping/review.html", context)
