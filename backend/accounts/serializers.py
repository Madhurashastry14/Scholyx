
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.db import transaction

from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.tokens import RefreshToken

from .models import StudentProfile


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(write_only=True)

    def validate_refresh(self, value):
        try:
            token = RefreshToken(value)

            if token.get(api_settings.USER_ID_CLAIM) != str(
                self.context["request"].user.id
            ):
                raise serializers.ValidationError(
                    "You cannot log out from another user's session."
                )

            return value

        except TokenError:
            raise serializers.ValidationError("Invalid or expired refresh token.")

    def save(self, **kwargs):
        token = RefreshToken(self.validated_data["refresh"])
        token.blacklist()


class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        required=True,
        validators=[validate_password],
    )

    class Meta:
        model = User
        fields = ["username", "email", "password"]

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "An account with this email already exists."
            )
        return value

    @transaction.atomic
    def create(self, validated_data):
        password = validated_data.pop("password")

        user = User(**validated_data)
        user.set_password(password)
        user.save()

        StudentProfile.objects.create(user=user)

        return user


class StudentProfileSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = StudentProfile
        fields = [
            "id",
            "email",
            "email_verified",
            "full_name",
            "date_of_birth",
            "gender",
            "state",
            "district",
            "category",
            "course",
            "branch",
            "year_of_study",
            "college",
            "percentage",
            "cgpa",
            "family_income",
            "pwd",
            "minority",
        ]
        read_only_fields = ["id", "email", "email_verified"]
