from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q


class NamedEligibilityOption(models.Model):
    code = models.CharField(max_length=100, unique=True, null=True)
    name = models.CharField(max_length=100)

    class Meta:
        abstract = True
        ordering = ("name",)

    def __str__(self):
        return self.name


class Category(NamedEligibilityOption):
	pass


class State(NamedEligibilityOption):
	pass


class District(NamedEligibilityOption):
	pass


class Course(NamedEligibilityOption):
	pass


class Branch(NamedEligibilityOption):
	pass


def validate_study_years(value):
    years = value if isinstance(value, list) else [value]
    if any(not isinstance(year, str) or year not in Scholarship.YearOfStudy.values for year in years):
        raise ValidationError("Select valid years of study.")
    if len(years) != len(set(years)):
        raise ValidationError("Select each year of study only once.")
    if "any" in years and len(years) > 1:
        raise ValidationError("Select Any year on its own.")


def study_year_filter(year):
    matches = Q(year_of_study=year)
    # Valid selections contain at most one entry per year choice.
    for index in range(len(Scholarship.YearOfStudy.choices)):
        matches |= Q(**{f"year_of_study__{index}": year})
    return matches


class Scholarship(models.Model):
	class Status(models.TextChoices):
		DRAFT = "draft", "Draft"
		ACTIVE = "active", "Active"
		CLOSED = "closed", "Closed"

	class Gender(models.TextChoices):
		ANY = "any", "Any"
		FEMALE = "female", "Female"
		MALE = "male", "Male"
		OTHER = "other", "Other"

	class YearOfStudy(models.TextChoices):
		ANY = "any", "Any year"
		FIRST = "1", "First year"
		SECOND = "2", "Second year"
		THIRD = "3", "Third year"
		FOURTH = "4", "Fourth year"
		FIFTH = "5", "Fifth year"
		SIXTH = "6", "Sixth year"
		POSTGRADUATE = "postgraduate", "Postgraduate"

	name = models.CharField(max_length=255)
	provider = models.CharField(max_length=255)
	description = models.TextField()
	amount = models.DecimalField(
		max_digits=12,
		decimal_places=2,
		validators=[MinValueValidator(0.01)],
	)
	deadline = models.DateField(null=True, blank=True)
	official_website = models.URLField(blank=True)
	application_url = models.URLField(blank=True)
	status = models.CharField(
		max_length=10,
		choices=Status.choices,
		default=Status.DRAFT,
	)

	minimum_percentage = models.DecimalField(
		max_digits=5,
		decimal_places=2,
		null=True,
		blank=True,
		validators=[MinValueValidator(0), MaxValueValidator(100)],
	)
	minimum_cgpa = models.DecimalField(
		max_digits=4,
		decimal_places=2,
		null=True,
		blank=True,
		validators=[MinValueValidator(0), MaxValueValidator(10)],
	)
	maximum_family_income = models.DecimalField(
		max_digits=12,
		decimal_places=2,
		null=True,
		blank=True,
		validators=[MinValueValidator(0)],
	)
	minimum_age = models.PositiveSmallIntegerField(null=True, blank=True)
	maximum_age = models.PositiveSmallIntegerField(null=True, blank=True)
	gender = models.CharField(
		max_length=10,
		choices=Gender.choices,
		null=True,
		blank=True,
	)
	category = models.ManyToManyField(Category, blank=True, related_name="scholarships")
	state = models.ManyToManyField(State, blank=True, related_name="scholarships")
	district = models.ManyToManyField(District, blank=True, related_name="scholarships")
	course = models.ManyToManyField(Course, blank=True, related_name="scholarships")
	branch = models.ManyToManyField(Branch, blank=True, related_name="scholarships")
	year_of_study = models.JSONField(null=True, blank=True, validators=[validate_study_years])
	pwd = models.BooleanField(null=True, blank=True)
	minority = models.BooleanField(null=True, blank=True)

	class Meta:
		ordering = (F("deadline").asc(nulls_last=True), "name")
		constraints = [
			models.CheckConstraint(
				condition=Q(amount__gt=0),
				name="scholarship_amount_positive",
			),
			models.CheckConstraint(
				condition=Q(minimum_percentage__isnull=True)
				| Q(minimum_percentage__gte=0, minimum_percentage__lte=100),
				name="scholarship_percentage_range",
			),
			models.CheckConstraint(
				condition=Q(minimum_cgpa__isnull=True)
				| Q(minimum_cgpa__gte=0, minimum_cgpa__lte=10),
				name="scholarship_cgpa_range",
			),
			models.CheckConstraint(
				condition=Q(maximum_family_income__isnull=True)
				| Q(maximum_family_income__gte=0),
				name="scholarship_income_nonnegative",
			),
			models.CheckConstraint(
				condition=Q(minimum_age__isnull=True)
				| Q(maximum_age__isnull=True)
				| Q(minimum_age__lte=F("maximum_age")),
				name="scholarship_age_range_valid",
			),
			models.CheckConstraint(
				condition=Q(status__in=("draft", "active", "closed")),
				name="scholarship_status_valid",
			),
			models.CheckConstraint(
				condition=Q(gender__isnull=True)
				| Q(gender__in=("any", "female", "male", "other")),
				name="scholarship_gender_valid",
			),
		]

	def __str__(self):
		return self.name


class RequiredDocument(models.Model):
	scholarship = models.ForeignKey(
		Scholarship,
		on_delete=models.CASCADE,
		related_name="required_documents",
	)
	name = models.CharField(max_length=150)
	description = models.TextField(blank=True)
	is_mandatory = models.BooleanField(default=True)

	class Meta:
		ordering = ("scholarship", "name")
		constraints = [
			models.UniqueConstraint(
				fields=("scholarship", "name"),
				name="unique_scholarship_required_document",
			),
		]

	def __str__(self):
		return f"{self.name} ({self.scholarship})"


class ScholarshipEmbedding(models.Model):
    scholarship = models.OneToOneField(Scholarship, on_delete=models.CASCADE, related_name="embedding")
    model_id = models.CharField(max_length=150)
    dimension = models.PositiveIntegerField()
    content_hash = models.CharField(max_length=64)
    generated_at = models.DateTimeField(auto_now=True)
    vector = models.BinaryField()
