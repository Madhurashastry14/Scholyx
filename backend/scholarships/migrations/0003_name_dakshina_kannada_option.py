from django.db import migrations


def name_dakshina_kannada_option(apps, schema_editor):
    district = apps.get_model("scholarships", "District")
    options = district.objects.using(schema_editor.connection.alias)
    if not options.filter(code__iexact="DK").update(name="Dakshina Kannada"):
        if not options.filter(code__iexact="DAKSHINA_KANNADA").exists():
            options.create(code="DK", name="Dakshina Kannada")


class Migration(migrations.Migration):
    dependencies = [
        ("scholarships", "0002_branch_code_category_code_course_code_district_code_and_more"),
    ]

    operations = [migrations.RunPython(name_dakshina_kannada_option, migrations.RunPython.noop)]
