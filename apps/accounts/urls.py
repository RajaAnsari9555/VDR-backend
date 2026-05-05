from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    # Authentication
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("token/refresh/", views.CustomTokenRefreshView.as_view(), name="token-refresh"),
    # Email verification
    path("verify-email/", views.VerifyEmailView.as_view(), name="verify-email"),
    path("resend-otp/", views.ResendOTPView.as_view(), name="resend-otp"),
    # 2FA
    path("verify-2fa/", views.Verify2FAView.as_view(), name="verify-2fa"),
    path("toggle-2fa/", views.Toggle2FAView.as_view(), name="toggle-2fa"),
    # Password
    path("change-password/", views.ChangePasswordView.as_view(), name="change-password"),
    path("password-reset/", views.PasswordResetRequestView.as_view(), name="password-reset"),
    path("password-reset/confirm/", views.PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    # Profile
    path("profile/", views.ProfileView.as_view(), name="profile"),
    # User management (admin)
    path("users/", views.UserListView.as_view(), name="user-list"),
    path("users/<uuid:pk>/", views.UserDetailAdminView.as_view(), name="user-detail"),
    path("users/<uuid:pk>/role/", views.ChangeUserRoleView.as_view(), name="change-user-role"),
    path("users/invite/", views.InviteUserView.as_view(), name="invite-user"),
    path("users/create/", views.CreateMemberView.as_view(), name="create-member"),
]
