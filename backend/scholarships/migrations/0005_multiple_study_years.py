from django.db import migrations, models

import scholarships.models


def copy_study_years(apps, schema_editor):
    scholarship = apps.get_model("scholarships", "Scholarship")
    records = scholarship.objects.using(schema_editor.connection.alias)
    for pk, year in records.exclude(legacy_study_year__isnull=True).values_list(
        "pk", "legacy_study_year"
    ).iterator():
        records.filter(pk=pk).update(year_of_study=year)


class Migration(migrations.Migration):
    dependencies = [
        ("scholarships", "0004_optional_deadline"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="scholarship",
            name="scholarship_year_valid",
        ),
        migrations.RenameField(
            model_name="scholarship",
            old_name="year_of_study",
            new_name="legacy_study_year",
        ),
        migrations.AddField(
            model_name="scholarship",
            name="year_of_study",
            field=models.JSONField(
                blank=True, null=True, validators=[scholarships.models.validate_study_years]
            ),
        ),
        migrations.RunPython(copy_study_years),
        migrations.RemoveField(
            model_name="scholarship",
            name="legacy_study_year",
        ),
    ]
