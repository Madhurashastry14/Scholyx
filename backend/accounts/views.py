
import hashlib
import logging

from django.contrib.auth.models import User
from django.db import transaction
from django.utils import timezone

from rest_framework import status
from rest_framework.decorators import (
    api_view,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from .models import StudentProfile, EmailVerificationToken
from .serializers import (
    LogoutSerializer,
    RegistrationSerializer,
    StudentProfileSerializer,
)
from .services import send_verification_email


logger = logging.getLogger(__name__)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    serializer = LogoutSerializer(
        data=request.data,
        context={"request": request},
    )
    serializer.is_valid(raise_exception=True)
    serializer.validated_data["refresh"].blacklist()

    return Response(
        {"message": "Logout successful."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
def register(request):
    serializer = RegistrationSerializer(data=request.data)

    if serializer.is_valid():
        profile = serializer.save()

        email_sent = False

        try:
            send_verification_email(profile)
            email_sent = True
        except Exception:
            logger.exception(
                "Failed to send verification email to user ID %s",
                profile.user.id,
            )

        return Response(
            {
                "message": "Registration successful.",
                "email_verification_sent": email_sent,
                "user": {
                    "id": profile.user.id,
                    "username": profile.user.username,
                    "email": profile.user.email,
                },
                "profile": {
                    "id": profile.id,
                    "full_name": profile.full_name,
                },
            },
            status=status.HTTP_201_CREATED,
        )

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
def verify_email(request):
    raw_token = request.data.get("token")

    if not isinstance(raw_token, str) or not raw_token.strip():
        return Response(
            {"detail": "A valid verification token is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    with transaction.atomic():
        try:
            verification_token = (
                EmailVerificationToken.objects
                .select_for_update()
                .select_related("student")
                .get(token_hash=token_hash)
            )
        except EmailVerificationToken.DoesNotExist:
            return Response(
                {"detail": "Invalid verification link."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if verification_token.used_at is not None:
            return Response(
                {"detail": "This verification link has already been used."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if verification_token.expires_at <= timezone.now():
            return Response(
                {"detail": "This verification link has expired."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        profile = verification_token.student
        profile.email_verified = True
        profile.save(update_fields=["email_verified"])

        verification_token.used_at = timezone.now()
        verification_token.save(update_fields=["used_at"])

    return Response(
        {"message": "Email verified successfully."},
        status=status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([ScopedRateThrottle])
def resend_verification_email_view(request):
    try:
        profile = request.user.student_profile
    except StudentProfile.DoesNotExist:
        return Response(
            {"detail": "Student profile not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if profile.email_verified:
        return Response(
            {"detail": "Your email address is already verified."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        send_verification_email(profile)
    except Exception:
        logger.exception(
            "Failed to resend verification email to user ID %s",
            request.user.id,
        )
        return Response(
            {
                "detail": (
                    "Unable to send verification email. "
                    "Please try again later."
                )
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )

    return Response(
        {"message": "Verification email sent successfully."},
        status=status.HTTP_200_OK,
    )


resend_verification_email_view.cls.throttle_scope = "email_verification"


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([ScopedRateThrottle])
def change_email_view(request):
    new_email = request.data.get("email")

    if not isinstance(new_email, str) or not new_email.strip():
        return Response(
            {"detail": "A valid email address is required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    from django.core.validators import validate_email
    from django.core.exceptions import ValidationError

    new_email = new_email.strip()

    try:
        validate_email(new_email)
    except ValidationError:
        return Response(
            {"detail": "Enter a valid email address."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if User.objects.filter(email__iexact=new_email).exclude(
        id=request.user.id
    ).exists():
        return Response(
            {"detail": "This email address is already registered."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    if request.user.email.lower() == new_email.lower():
        return Response(
            {"detail": "This is already your registered email address."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        profile = request.user.student_profile
    except StudentProfile.DoesNotExist:
        return Response(
            {"detail": "Student profile not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    with transaction.atomic():
        now = timezone.now()

        # Invalidate all previous unused verification links.
        EmailVerificationToken.objects.filter(
            student=profile,
            used_at__isnull=True,
        ).update(used_at=now)

        request.user.email = new_email
        request.user.save(update_fields=["email"])

        profile.email_verified = False
        profile.save(update_fields=["email_verified"])

    try:
        send_verification_email(profile)
    except Exception:
        logger.exception(
            "Failed to send email verification after email change "
            "for user ID %s",
            request.user.id,
        )
        return Response(
            {
                "message": "Email address updated, but verification email "
                "could not be sent. Please use the resend option.",
                "email_verified": False,
            },
            status=status.HTTP_200_OK,
        )

    return Response(
        {
            "message": "Email address updated. Please verify your new email.",
            "email": new_email,
            "email_verified": False,
        },
        status=status.HTTP_200_OK,
    )


change_email_view.cls.throttle_scope = "email_verification"


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated])
def my_profile(request):
    try:
        profile = request.user.student_profile
    except StudentProfile.DoesNotExist:
        return Response(
            {"detail": "Student profile not found."},
            status=status.HTTP_404_NOT_FOUND,
        )

    if request.method == "GET":
        serializer = StudentProfileSerializer(profile)
        return Response(serializer.data, status=status.HTTP_200_OK)

    serializer = StudentProfileSerializer(
        profile,
        data=request.data,
        partial=True,
    )

    if serializer.is_valid():
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    return Response(
        serializer.errors,
        status=status.HTTP_400_BAD_REQUEST,
    )
