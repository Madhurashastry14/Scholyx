from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from applications.models import Application, Scholarship
from applications.services import send_deadline_reminder


class Command(BaseCommand):
    help = "Send reminders for active scholarships with deadlines in two days."

    def handle(self, *args, **options):
        target_date = timezone.localdate() + timedelta(days=2)

        applications = Application.objects.select_related(
            "student",
            "scholarship",
        ).filter(
            status=Application.Status.INTERESTED,
            scholarship__status=Scholarship.Status.ACTIVE,
            scholarship__deadline=target_date,
            student__student_profile__email_verified=True,
        ).exclude(
            student__email="",
        )

        sent_count = 0

        for application in applications:
            if send_deadline_reminder(application):
                sent_count += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Reminder job completed. Sent: {sent_count}"
            )
        )