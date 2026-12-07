from collections import Counter

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import StudentProfile
from scholarships.models import Branch, Category, Course, District, State
from scholarships.option_catalog import district_rows


class Command(BaseCommand):
    help = "Populate scholarship eligibility pickers with profile choices and India LGD districts"

    @transaction.atomic
    def handle(self, *args, **options):
        catalogs = (
            (State, StudentProfile.STATE_CHOICES, {}),
            (Category, StudentProfile.CATEGORY_CHOICES, {"GENERAL": {"gen", "gm"}}),
            (Course, StudentProfile.COURSE_CHOICES, {"BE_BTECH": {"engg", "engineering"}}),
            (Branch, StudentProfile.BRANCH_CHOICES, {"CSE": {"cs"}}),
            (District, [(row["code"], row["name"]) for row in district_rows()], {"LGD_534": {"dk", "dakshina_kannada"}}),
        )
        for model, choices, aliases in catalogs:
            existing = list(model.objects.all())
            by_code = {item.code.casefold(): item for item in existing if item.code}
            by_name = {item.name.casefold(): item for item in existing}
            names = Counter(name.casefold() for _, name in choices)
            additions = []
            renamed = []
            for code, name in choices:
                item = by_code.get(code.casefold())
                if item is None:
                    item = next((by_code[key] for key in sorted(aliases.get(code, ())) if key in by_code), None)
                if item is None and names[name.casefold()] == 1 and model is not State:
                    item = by_name.get(name.casefold())
                if item is None:
                    additions.append(model(code=code, name=name))
                elif item.name != name and (item.name.casefold() == name.casefold() or
                                             item.name.casefold() in aliases.get(code, ())):
                    item.name = name
                    renamed.append(item)
            model.objects.bulk_create(additions)
            model.objects.bulk_update(renamed, ["name"])
            self.stdout.write(f"{model.__name__}: {len(choices)} catalog options, "
                              f"{len(additions)} added, {len(renamed)} labels standardized")
