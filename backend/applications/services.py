
import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone

from accounts.models import StudentProfile
from .models import Application, ScholarshipDeadlineReminder


logger = logging.getLogger(__name__)


def send_deadline_reminder(application):
    student = application.student
    scholarship = application.scholarship

    try:
        profile = student.student_profile
    except StudentProfile.DoesNotExist:
        logger.warning(
            "Student profile not found for user %s",
            student.id,
        )
        return False

    # Recheck eligibility immediately before sending.
    if not profile.email_verified:
        return False

    if not student.email:
        return False

    if application.status != Application.Status.INTERESTED:
        return False

    if scholarship.status != "active":
        return False

    if scholarship.deadline != timezone.localdate() + timedelta(days=2):
        return False

    # Create or retrieve the reminder record.
    reminder, _ = ScholarshipDeadlineReminder.objects.get_or_create(
        student=student,
        scholarship=scholarship,
        deadline=scholarship.deadline,
    )

    # Prevent duplicate emails.
    if reminder.sent_at:
        return False

    reminder.attempts += 1
    reminder.last_error = ""
    reminder.save(
        update_fields=["attempts", "last_error", "updated_at"]
    )

    details_url = (
        f"{settings.FRONTEND_URL.rstrip('/')}/scholarships/{scholarship.id}"
    )

    context = {
        "student_name": profile.full_name or student.username,
        "scholarship_name": scholarship.name,
        "provider": scholarship.provider,
        "amount": scholarship.amount,
        "deadline": scholarship.deadline,
        "remaining_days": 2,
        "details_url": details_url,
        "application_url": scholarship.application_url,
    }

    try:
        html_content = render_to_string(
            "emails/scholarship_deadline_reminder.html",
            context,
        )

        text_content = (
            f"Hello {context['student_name']},\n\n"
            f"The deadline for {scholarship.name} is "
            f"{scholarship.deadline}.\n"
            f"Only 2 days remain to apply.\n\n"
            f"Provider: {scholarship.provider}\n"
            f"Amount: {scholarship.amount}\n\n"
            f"Scholarship details: {details_url}\n"
        )

        if scholarship.application_url:
            text_content += (
                f"Official application link: "
                f"{scholarship.application_url}\n"
            )

        text_content += "\nGood luck!\nTeam Scholyx"

        email = EmailMultiAlternatives(
            subject="Scholarship Deadline Reminder – 2 Days Remaining",
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[student.email],
        )

        email.attach_alternative(html_content, "text/html")
        email.send(fail_silently=False)

        reminder.sent_at = timezone.now()
        reminder.last_error = ""
        reminder.save(
            update_fields=["sent_at", "last_error", "updated_at"]
        )

        return True

    except Exception as error:
        reminder.last_error = str(error)
        reminder.save(
            update_fields=["last_error", "updated_at"]
        )

        logger.exception(
            "Failed scholarship reminder for student %s, scholarship %s",
            student.id,
            scholarship.id,
        )
        return False
