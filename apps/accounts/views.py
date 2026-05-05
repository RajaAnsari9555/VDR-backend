import logging

from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenRefreshView

from apps.audit.utils import log_action
from apps.core.utils import get_client_ip

from .permissions import IsOrgAdmin, IsSuperAdmin
from .serializers import (
    ChangePasswordSerializer,
    OTPVerifySerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    UserDetailSerializer,
    UserInviteSerializer,
    UserListSerializer,
    UserRegistrationSerializer,
    UserUpdateSerializer,
)
from .services import OTPRateLimitExceeded, generate_otp, verify_otp
from .tasks import send_otp_email, send_welcome_email

logger = logging.getLogger(__name__)

User = get_user_model()


# =============================================================================
# AUTHENTICATION VIEWS
# =============================================================================


class RegisterView(generics.CreateAPIView):
    """User registration endpoint."""

    serializer_class = UserRegistrationSerializer
    permission_classes = [permissions.AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Validate password complexity
        try:
            validate_password(serializer.validated_data["password"])
        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Password validation failed.",
                    "data": None,
                    "errors": {"password": list(e.messages)},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user = serializer.save()

        # Generate email verification OTP
        try:
            otp = generate_otp(user, purpose="email_verify")
            send_otp_email.delay(str(user.id), otp.code, "email_verify")
        except OTPRateLimitExceeded:
            pass  # User just registered, unlikely but safe

        log_action(
            user=user,
            action="register",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
            details={"email": user.email},
        )

        return Response(
            {
                "success": True,
                "message": "Registration successful. Please check your email to verify your account.",
                "data": {"email": user.email},
                "errors": None,
            },
            status=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """
    JWT login endpoint with proper 2FA support.
    Does NOT issue tokens until 2FA is verified (if enabled).
    """

    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        email = request.data.get("email", "").lower().strip()
        password = request.data.get("password", "")
        corporate_id = request.data.get("corporate_id", "").strip()

        if not email or not password:
            return Response(
                {
                    "success": False,
                    "message": "Email and password are required.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Authenticate credentials (username=email since USERNAME_FIELD='email')
        user = authenticate(request, username=email, password=password)

        if user is None:
            return Response(
                {
                    "success": False,
                    "message": "Invalid email or password.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # If corporate_id is provided, verify the user belongs to that organization
        if corporate_id:
            from apps.organizations.models import Organization

            try:
                org = Organization.objects.get(slug__iexact=corporate_id)
            except Organization.DoesNotExist:
                return Response(
                    {
                        "success": False,
                        "message": "Invalid Corporate ID. Please check and try again.",
                        "data": None,
                        "errors": None,
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if user.organization_id != org.id:
                return Response(
                    {
                        "success": False,
                        "message": "You do not belong to this organization.",
                        "data": None,
                        "errors": None,
                    },
                    status=status.HTTP_403_FORBIDDEN,
                )

        # Check email verification
        if not user.is_email_verified:
            return Response(
                {
                    "success": False,
                    "message": "Please verify your email address before logging in.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Check active status
        if not user.is_active:
            return Response(
                {
                    "success": False,
                    "message": "Your account has been deactivated.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Check organization active status
        if user.organization and not user.organization.is_active:
            return Response(
                {
                    "success": False,
                    "message": "Your organization has been deactivated.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # If 2FA is enabled, send OTP and DON'T issue tokens yet
        if user.is_2fa_enabled:
            try:
                otp = generate_otp(user, purpose="login")
                send_otp_email.delay(str(user.id), otp.code, "login")
            except OTPRateLimitExceeded:
                return Response(
                    {
                        "success": False,
                        "message": "Too many OTP requests. Please wait before trying again.",
                        "data": None,
                        "errors": None,
                    },
                    status=status.HTTP_429_TOO_MANY_REQUESTS,
                )

            return Response(
                {
                    "success": True,
                    "message": "OTP sent to your email. Please verify to complete login.",
                    "data": {"requires_2fa": True, "email": user.email},
                    "errors": None,
                },
                status=status.HTTP_200_OK,
            )

        # No 2FA — issue tokens directly
        refresh = RefreshToken.for_user(user)
        # Add custom claims
        refresh["email"] = user.email
        refresh["role"] = user.role
        refresh["is_super_admin"] = user.is_super_admin
        if user.organization:
            refresh["org_id"] = str(user.organization.id)

        # Update last login IP
        user.last_login_ip = get_client_ip(request)
        user.save(update_fields=["last_login_ip"])

        log_action(
            user=user,
            action="login",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
        )

        return Response(
            {
                "success": True,
                "message": "Login successful.",
                "data": {
                    "access": str(refresh.access_token),
                    "refresh": str(refresh),
                    "user": UserDetailSerializer(user).data,
                },
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Logout endpoint - blacklists the refresh token."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        try:
            refresh_token = request.data.get("refresh")
            if refresh_token:
                token = RefreshToken(refresh_token)
                token.blacklist()

            log_action(
                user=request.user,
                action="logout",
                resource_type="user",
                resource_id=str(request.user.id),
                ip_address=get_client_ip(request),
            )

            return Response(
                {
                    "success": True,
                    "message": "Successfully logged out.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_200_OK,
            )
        except Exception:
            return Response(
                {
                    "success": False,
                    "message": "Invalid refresh token.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )


class CustomTokenRefreshView(TokenRefreshView):
    """Custom token refresh with rotation."""

    pass


# =============================================================================
# OTP VIEWS
# =============================================================================


class VerifyEmailView(APIView):
    """Verify email using OTP."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        code = serializer.validated_data["otp"]

        try:
            user = User.objects.get(email=email.lower())
        except User.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "User not found.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        success, message = verify_otp(user, code, purpose="email_verify")

        if success:
            user.is_email_verified = True
            user.save(update_fields=["is_email_verified", "updated_at"])

            # Send welcome email
            send_welcome_email.delay(str(user.id))

            log_action(
                user=user,
                action="email_verified",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=get_client_ip(request),
            )

            return Response(
                {
                    "success": True,
                    "message": "Email verified successfully.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {
                "success": False,
                "message": message,
                "data": None,
                "errors": None,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )


class ResendOTPView(APIView):
    """Resend OTP to user's email."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        email = request.data.get("email")
        purpose = request.data.get("purpose", "email_verify")

        if not email:
            return Response(
                {
                    "success": False,
                    "message": "Email is required.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            user = User.objects.get(email=email.lower())
        except User.DoesNotExist:
            # Don't reveal user existence
            return Response(
                {
                    "success": True,
                    "message": "If an account exists with this email, an OTP has been sent.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_200_OK,
            )

        try:
            otp = generate_otp(user, purpose=purpose)
            send_otp_email.delay(str(user.id), otp.code, purpose)
        except OTPRateLimitExceeded:
            pass  # Don't reveal rate limit to prevent enumeration

        return Response(
            {
                "success": True,
                "message": "If an account exists with this email, an OTP has been sent.",
                "data": None,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class Verify2FAView(APIView):
    """Verify 2FA OTP and return tokens."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        code = serializer.validated_data["otp"]

        try:
            user = User.objects.get(email=email.lower())
        except User.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "User not found.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        success, message = verify_otp(user, code, purpose="login")

        if success:
            refresh = RefreshToken.for_user(user)
            # Add custom claims
            refresh["email"] = user.email
            refresh["role"] = user.role
            refresh["is_super_admin"] = user.is_super_admin
            if user.organization:
                refresh["org_id"] = str(user.organization.id)

            # Update last login IP
            user.last_login_ip = get_client_ip(request)
            user.save(update_fields=["last_login_ip"])

            log_action(
                user=user,
                action="login_2fa",
                resource_type="user",
                resource_id=str(user.id),
                ip_address=get_client_ip(request),
            )

            return Response(
                {
                    "success": True,
                    "message": "Login successful.",
                    "data": {
                        "access": str(refresh.access_token),
                        "refresh": str(refresh),
                        "user": UserDetailSerializer(user).data,
                    },
                    "errors": None,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {
                "success": False,
                "message": message,
                "data": None,
                "errors": None,
            },
            status=status.HTTP_400_BAD_REQUEST,
        )


# =============================================================================
# PASSWORD VIEWS
# =============================================================================


class ChangePasswordView(APIView):
    """Change password for authenticated user."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        if not user.check_password(serializer.validated_data["old_password"]):
            return Response(
                {
                    "success": False,
                    "message": "Incorrect current password.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_password(serializer.validated_data["new_password"], user)
        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Password validation failed.",
                    "data": None,
                    "errors": {"password": list(e.messages)},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(serializer.validated_data["new_password"])
        user.save()

        log_action(
            user=user,
            action="password_changed",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
        )

        return Response(
            {
                "success": True,
                "message": "Password changed successfully.",
                "data": None,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetRequestView(APIView):
    """Request password reset - sends OTP."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        try:
            user = User.objects.get(email=email.lower())
            otp = generate_otp(user, purpose="password_reset")
            send_otp_email.delay(str(user.id), otp.code, "password_reset")
        except User.DoesNotExist:
            pass  # Don't reveal user existence
        except OTPRateLimitExceeded:
            pass  # Don't reveal rate limit

        return Response(
            {
                "success": True,
                "message": "If an account exists with this email, a password reset OTP has been sent.",
                "data": None,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """Confirm password reset with OTP."""

    permission_classes = [permissions.AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"]
        code = serializer.validated_data["otp"]
        new_password = serializer.validated_data["new_password"]

        try:
            user = User.objects.get(email=email.lower())
        except User.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "User not found.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        success, message = verify_otp(user, code, purpose="password_reset")

        if not success:
            return Response(
                {
                    "success": False,
                    "message": message,
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            validate_password(new_password, user)
        except DjangoValidationError as e:
            return Response(
                {
                    "success": False,
                    "message": "Password validation failed.",
                    "data": None,
                    "errors": {"password": list(e.messages)},
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(new_password)
        user.save()

        log_action(
            user=user,
            action="password_reset",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
        )

        return Response(
            {
                "success": True,
                "message": "Password reset successfully.",
                "data": None,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


# =============================================================================
# PROFILE VIEWS
# =============================================================================


class ProfileView(generics.RetrieveUpdateAPIView):
    """Get or update the current user's profile."""

    permission_classes = [permissions.IsAuthenticated]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return UserUpdateSerializer
        return UserDetailSerializer

    def get_object(self):
        return self.request.user


class Toggle2FAView(APIView):
    """Enable/disable 2FA for the current user."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        user.is_2fa_enabled = not user.is_2fa_enabled
        user.save(update_fields=["is_2fa_enabled", "updated_at"])

        status_text = "enabled" if user.is_2fa_enabled else "disabled"

        log_action(
            user=user,
            action=f"2fa_{status_text}",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
        )

        return Response(
            {
                "success": True,
                "message": f"Two-factor authentication {status_text}.",
                "data": {"is_2fa_enabled": user.is_2fa_enabled},
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


# =============================================================================
# USER MANAGEMENT VIEWS (Admin)
# =============================================================================


class UserListView(generics.ListAPIView):
    """List users in the same organization (admin/super admin)."""

    serializer_class = UserListSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]
    filterset_fields = ["role", "is_active"]
    search_fields = ["email", "first_name", "last_name"]
    ordering_fields = ["created_at", "email", "first_name"]

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            org_id = self.request.query_params.get("organization")
            if org_id:
                return User.objects.filter(organization_id=org_id)
            return User.objects.all()
        return User.objects.filter(organization=user.organization)


class UserDetailAdminView(generics.RetrieveUpdateDestroyAPIView):
    """Admin view for managing individual users."""

    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return UserUpdateSerializer
        return UserDetailSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            return User.objects.all()
        return User.objects.filter(organization=user.organization)

    def destroy(self, request, *args, **kwargs):
        """Permanently delete a member from the company."""
        user_obj = self.get_object()
        user_email = user_obj.email
        user_id = str(user_obj.id)

        log_action(
            user=request.user,
            action="user_deleted",
            resource_type="user",
            resource_id=user_id,
            ip_address=get_client_ip(request),
            details={"deleted_user": user_email},
        )

        user_obj.delete()

        return Response(
            {
                "success": True,
                "message": "Member deleted successfully.",
                "data": None,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class InviteUserView(APIView):
    """Invite a user to the organization."""

    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def post(self, request):
        serializer = UserInviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data["email"].lower()
        org = request.user.organization

        if not org and not request.user.is_super_admin:
            return Response(
                {
                    "success": False,
                    "message": "You must belong to an organization to invite users.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Check if user already exists
        if User.objects.filter(email=email).exists():
            return Response(
                {
                    "success": False,
                    "message": "A user with this email already exists.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_409_CONFLICT,
            )

        # Create user with temporary password
        import secrets

        temp_password = secrets.token_urlsafe(16)
        user = User.objects.create_user(
            email=email,
            password=temp_password,
            first_name=serializer.validated_data["first_name"],
            last_name=serializer.validated_data["last_name"],
            role=serializer.validated_data["role"],
            organization=org,
            is_email_verified=False,
        )

        # Generate email verification OTP
        try:
            otp = generate_otp(user, purpose="email_verify")
            send_otp_email.delay(str(user.id), otp.code, "email_verify")
        except OTPRateLimitExceeded:
            pass

        log_action(
            user=request.user,
            action="user_invited",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
            details={
                "invited_email": email,
                "role": serializer.validated_data["role"],
            },
        )

        return Response(
            {
                "success": True,
                "message": "User invited successfully. An email verification link has been sent.",
                "data": UserListSerializer(user).data,
                "errors": None,
            },
            status=status.HTTP_201_CREATED,
        )


class ChangeUserRoleView(APIView):
    """Change a user's role within the organization."""

    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def post(self, request, pk):
        role = request.data.get("role")
        if role not in ["admin", "partner", "viewer"]:
            return Response(
                {
                    "success": False,
                    "message": "Invalid role. Must be admin, partner, or viewer.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            if request.user.is_super_admin:
                user_obj = User.objects.get(pk=pk)
            else:
                user_obj = User.objects.get(
                    pk=pk, organization=request.user.organization
                )
        except User.DoesNotExist:
            return Response(
                {
                    "success": False,
                    "message": "User not found.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        old_role = user_obj.role
        user_obj.role = role
        user_obj.save(update_fields=["role", "updated_at"])

        log_action(
            user=request.user,
            action="role_changed",
            resource_type="user",
            resource_id=str(user_obj.id),
            ip_address=get_client_ip(request),
            details={
                "target_user": user_obj.email,
                "old_role": old_role,
                "new_role": role,
            },
        )

        return Response(
            {
                "success": True,
                "message": f"User role changed to {role}.",
                "data": UserDetailSerializer(user_obj).data,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class CreateMemberView(APIView):
    """
    Create a new member in the admin's organization.
    Members are created with role='viewer' and can only access
    folders/files they are explicitly granted permission to.
    """

    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def post(self, request):
        email = request.data.get("email", "").lower().strip()
        password = request.data.get("password", "")
        first_name = request.data.get("first_name", "").strip()
        last_name = request.data.get("last_name", "").strip()

        if not email or not password or not first_name or not last_name:
            return Response(
                {
                    "success": False,
                    "message": "First name, last name, email, and password are required.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        org = request.user.organization
        if not org and not request.user.is_super_admin:
            return Response(
                {
                    "success": False,
                    "message": "You must belong to an organization to create members.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if User.objects.filter(email=email).exists():
            return Response(
                {
                    "success": False,
                    "message": "A user with this email already exists.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_409_CONFLICT,
            )

        user = User.objects.create_user(
            email=email,
            password=password,
            first_name=first_name,
            last_name=last_name,
            role="viewer",
            organization=org,
            is_email_verified=True,
            is_active=True,
        )

        log_action(
            user=request.user,
            action="member_created",
            resource_type="user",
            resource_id=str(user.id),
            ip_address=get_client_ip(request),
            details={
                "created_email": email,
                "role": "viewer",
            },
        )

        return Response(
            {
                "success": True,
                "message": "Member created successfully.",
                "data": UserListSerializer(user).data,
                "errors": None,
            },
            status=status.HTTP_201_CREATED,
        )

