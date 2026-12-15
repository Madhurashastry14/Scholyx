from django.core.management.base import BaseCommand

from scholarships.embeddings import rebuild


class Command(BaseCommand):
    help = "Index new and changed scholarships from the local model cache."

    def add_arguments(self, parser):
        parser.add_argument("--force", action="store_true")

    def handle(self, *args, **options):
        self.stdout.write(f"Indexed {rebuild(force=options['force'])} scholarships.")
