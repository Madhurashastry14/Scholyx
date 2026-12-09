from secrets import token_urlsafe

from django import forms
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse

from .admin_import import ScholarshipJSONImportForm

from .option_catalog import district_option_label
from .models import (
	Branch,
	Category,
	Course,
	District,
	RequiredDocument,
	Scholarship,
	State,
	study_year_filter,
)


class RequiredDocumentInline(admin.TabularInline):
	model = RequiredDocument
	extra = 0

	def get_extra(self, request, obj=None, **kwargs):
		if hasattr(request, "scholarship_import"):
			return len(request.scholarship_import["documents"])
		return super().get_extra(request, obj, **kwargs)


class ScholarshipAdminForm(forms.ModelForm):
	year_of_study = forms.MultipleChoiceField(
		choices=Scholarship.YearOfStudy.choices,
		required=False,
		widget=forms.CheckboxSelectMultiple,
	)

	class Meta:
		model = Scholarship
		fields = "__all__"

	def clean_year_of_study(self):
		years = self.cleaned_data["year_of_study"]
		if len(years) == 1:
			return years[0]
		return years or None


class StudyYearFilter(admin.SimpleListFilter):
	title = "year of study"
	parameter_name = "year_of_study"

	def lookups(self, request, model_admin):
		return Scholarship.YearOfStudy.choices

	def queryset(self, request, queryset):
		year = self.value()
		if year in Scholarship.YearOfStudy.values:
			return queryset.filter(study_year_filter(year))
		return queryset


@admin.register(Scholarship)
class ScholarshipAdmin(admin.ModelAdmin):
	change_list_template = "admin/scholarships/scholarship/change_list.html"
	change_form_template = "admin/scholarships/scholarship/change_form.html"
	import_session_key = "scholarship_json_review"

	def get_urls(self):
		return [
			path("import-json/", self.admin_site.admin_view(self.import_json_view),
				 name="scholarships_scholarship_import_json"),
		] + super().get_urls()

	def import_json_view(self, request):
		if not self.has_add_permission(request):
			raise PermissionDenied
		url = reverse("admin:scholarships_scholarship_import_json", current_app=self.admin_site.name)
		can_add_documents = RequiredDocumentInline(self.model, self.admin_site).has_add_permission(request, None)
		token = request.GET.get("review")
		if token:
			saved = request.session.get(self.import_session_key, {})
			if token != saved.get("token"):
				self.message_user(request, "This preview has expired. Import the JSON again.", messages.WARNING)
				return redirect(url)
			request.scholarship_import = saved["preview"]
			if saved["preview"]["documents"] and not can_add_documents:
				raise PermissionDenied
			return self.add_view(
				request, form_url=f"{url}?review={token}", extra_context={"scholarship_import_review": True},
			)

		form = ScholarshipJSONImportForm(
			request.POST if request.method == "POST" else None,
			request.FILES if request.method == "POST" else None,
		)
		if request.method == "POST" and form.is_valid():
			preview = form.cleaned_data["preview"]
			if preview["documents"] and not can_add_documents:
				form.add_error(None, "You need permission to add required documents to import this scholarship.")
			else:
				token = token_urlsafe(24)
				request.session[self.import_session_key] = {"token": token, "preview": preview}
				return redirect(f"{url}?review={token}")
		request.current_app = self.admin_site.name
		return TemplateResponse(request, "admin/scholarships/scholarship/import_json.html", {
			**self.admin_site.each_context(request),
			"opts": self.model._meta,
			"title": "Import scholarship JSON",
			"form": form,
		})

	def get_changeform_initial_data(self, request):
		if hasattr(request, "scholarship_import"):
			return request.scholarship_import["scholarship"]
		return super().get_changeform_initial_data(request)

	def get_readonly_fields(self, request, obj=None):
		fields = super().get_readonly_fields(request, obj)
		return (*fields, "status") if hasattr(request, "scholarship_import") else fields

	def get_formset_kwargs(self, request, obj, inline, prefix):
		kwargs = super().get_formset_kwargs(request, obj, inline, prefix)
		if request.method != "POST" and isinstance(inline, RequiredDocumentInline):
			if hasattr(request, "scholarship_import"):
				kwargs["initial"] = request.scholarship_import["documents"]
		return kwargs

	def save_model(self, request, obj, form, change):
		if hasattr(request, "scholarship_import"):
			obj.status = Scholarship.Status.DRAFT
		super().save_model(request, obj, form, change)

	def response_add(self, request, obj, post_url_continue=None):
		if hasattr(request, "scholarship_import"):
			request.session.pop(self.import_session_key, None)
		return super().response_add(request, obj, post_url_continue)

	list_display = ("name", "provider", "amount", "display_deadline", "status")
	form = ScholarshipAdminForm
	list_filter = ("status", "gender", StudyYearFilter, "pwd", "minority")
	search_fields = ("name", "provider")
	filter_horizontal = ("category", "state", "district", "course", "branch")
	date_hierarchy = "deadline"
	inlines = (RequiredDocumentInline,)

	@admin.display(description="Deadline", ordering="deadline", empty_value="No fixed deadline")
	def display_deadline(self, obj):
		return obj.deadline

	def formfield_for_dbfield(self, db_field, request, **kwargs):
		field = super().formfield_for_dbfield(db_field, request, **kwargs)
		if field is not None and db_field.name in self.filter_horizontal:
			field.widget.can_add_related = False
			field.widget.can_change_related = False
			field.widget.can_delete_related = False
			if db_field.name == "district":
				field.label_from_instance = district_option_label
		return field


@admin.register(RequiredDocument)
class RequiredDocumentAdmin(admin.ModelAdmin):
	list_display = ("name", "scholarship", "is_mandatory")
	list_filter = ("is_mandatory",)
	search_fields = ("name", "scholarship__name")


@admin.register(Branch, Category, Course, District, State)
class EligibilityOptionAdmin(admin.ModelAdmin):
    list_display = ("code", "name")
    search_fields = ("code", "name")