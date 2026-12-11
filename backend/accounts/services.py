
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

from .models import EmailVerificationToken


def send_verification_email(student_profile):
    email = student_profile.user.email

    if not email:
        raise ValueError("Student does not have an email address.")

    # Generate a secure random token.
    raw_token = secrets.token_urlsafe(32)

    # Store only the SHA-256 hash in the database.
    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    now = timezone.now()

    # Invalidate previous unused verification tokens.
    with transaction.atomic():
        EmailVerificationToken.objects.filter(
            student=student_profile,
            used_at__isnull=True,
        ).update(used_at=now)

        token = EmailVerificationToken.objects.create(
            student=student_profile,
            token_hash=token_hash,
            expires_at=now + timedelta(hours=24),
        )

    # Build the frontend verification URL.
    verification_url = (
        f"{settings.FRONTEND_URL.rstrip('/')}/verify-email?"
        f"{urlencode({'token': raw_token})}"
    )

    context = {
        "student_name": student_profile.full_name,
        "verification_url": verification_url,
        "expiry_hours": 24,
    }

    html_content = render_to_string(
        "emails/email_verification.html",
        context,
    )

    text_content = (
        f"Hello {student_profile.full_name},\n\n"
        "Please verify your Scholyx email address using this link:\n"
        f"{verification_url}\n\n"
        "This link expires in 24 hours.\n"
        "If you did not create this account, you can ignore this email."
    )

    email_message = EmailMultiAlternatives(
        subject="Verify your email address – Scholyx",
        body=text_content,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[email],
    )

    email_message.attach_alternative(
        html_content,
        "text/html",
    )

    try:
        email_message.send(fail_silently=False)
    except Exception:
        # Invalidate the token if email delivery fails.
        token.used_at = timezone.now()
        token.save(update_fields=["used_at"])
        raise

    return token
