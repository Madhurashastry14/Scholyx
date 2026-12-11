
from django.urls import path

from rest_framework_simplejwt.views import (
    TokenObtainPairView,
    TokenRefreshView,
)

from .views import (
    logout,
    register,
    my_profile,
    verify_email,
    resend_verification_email_view,
    change_email_view,
)


urlpatterns = [
    path("register/", register, name="register"),
    path("logout/", logout, name="logout"),
    path("login/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("verify-email/", verify_email, name="verify_email"),
    path(
        "resend-verification/",
        resend_verification_email_view,
        name="resend_verification",
    ),
    path("change-email/", change_email_view, name="change_email"),
]
