
from decimal import Decimal

from django.db.models import Q
from rest_framework import serializers

from .models import (
    Branch,
    Category,
    Course,
    District,
    RequiredDocument,
    Scholarship,
    State,
)


class RequiredDocumentSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequiredDocument
        fields = [
            "id",
            "name",
            "description",
            "is_mandatory",
        ]


class ScholarshipSerializer(serializers.ModelSerializer):
    category = serializers.StringRelatedField(many=True, read_only=True)
    state = serializers.StringRelatedField(many=True, read_only=True)
    district = serializers.StringRelatedField(many=True, read_only=True)
    course = serializers.StringRelatedField(many=True, read_only=True)
    branch = serializers.StringRelatedField(many=True, read_only=True)

    required_documents = RequiredDocumentSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Scholarship
        fields = [
            "id",
            "name",
            "provider",
            "description",
            "amount",
            "deadline",
            "status",
            "official_website",
            "application_url",
            "minimum_percentage",
            "minimum_cgpa",
            "maximum_family_income",
            "minimum_age",
            "maximum_age",
            "gender",
            "category",
            "state",
            "district",
            "course",
            "branch",
            "year_of_study",
            "pwd",
            "minority",
            "required_documents",
        ]

class ScholarshipListSerializer(serializers.ModelSerializer):
    category = serializers.StringRelatedField(many=True, read_only=True)
    course = serializers.StringRelatedField(many=True, read_only=True)

    class Meta:
        model = Scholarship
        fields = [
            "id",
            "name",
            "provider",
            "description",
            "amount",
            "deadline",
            "category",
            "course",
        ]


class ScholarshipQuerySerializer(serializers.Serializer):
    search = serializers.CharField(required=False, allow_blank=False)
    amount = serializers.DecimalField(
        required=False,
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0.01"),
    )
    min_amount = serializers.DecimalField(
        required=False,
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
    )
    deadline_before = serializers.DateField(required=False)
    course = serializers.CharField(required=False)
    branch = serializers.CharField(required=False)
    category = serializers.CharField(required=False)
    state = serializers.CharField(required=False)
    district = serializers.CharField(required=False)
    gender = serializers.ChoiceField(
        required=False,
        choices=Scholarship.Gender.choices,
    )
    year_of_study = serializers.ChoiceField(
        required=False,
        choices=Scholarship.YearOfStudy.choices,
    )

    option_models = {
        "course": Course,
        "branch": Branch,
        "category": Category,
        "state": State,
        "district": District,
    }

    def validate(self, attrs):
        for field_name, model in self.option_models.items():
            value = attrs.get(field_name)
            if value is None:
                continue

            if not model.objects.filter(
                Q(code__iexact=value) | Q(name__iexact=value)
            ).exists():
                raise serializers.ValidationError(
                    {field_name: "Select a valid option code or name."}
                )

        return attrs


class NaturalSearchSerializer(serializers.Serializer):
    automatic = serializers.BooleanField(default=False, help_text="Prefer literal keyword matches for plain text.")
    query = serializers.CharField(max_length=400, trim_whitespace=False)
    filters = ScholarshipQuerySerializer(required=False)
    page = serializers.IntegerField(min_value=1, default=1)
    page_size = serializers.IntegerField(min_value=1, max_value=30, default=9)

    def validate(self, attrs):
        if set(self.initial_data) - set(self.fields):
            raise serializers.ValidationError("Unsupported request fields.")
        raw = self.initial_data.get("query")
        if not isinstance(raw, str) or not any(c.isalpha() or c.isdigit() for c in raw):
            raise serializers.ValidationError({"query": "Enter a search phrase."})
        filters = self.initial_data.get("filters", {})
        if set(filters) - set(self.fields["filters"].fields) or any(
            len(str(value)) > 100 for value in filters.values()
        ):
            raise serializers.ValidationError({"filters": "Unsupported or oversized filter."})
        return attrs
