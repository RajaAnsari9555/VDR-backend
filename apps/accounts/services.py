import secrets
import string

from django.conf import settings
from django.utils import timezone

from .models import EmailOTP


# OTP rate limiting constants
OTP_COOLDOWN_SECONDS = 60  # Min time between OTP requests
OTP_MAX_PER_HOUR = 5  # Max OTPs per email per hour


def generate_otp(user, purpose="login"):
    """
    Generate a cryptographically secure 6-digit OTP for the user.
    Enforces rate limiting: cooldown between requests and max per hour.
    """
    # Rate limit: check cooldown since last OTP
    recent_otp = EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
    ).order_by("-created_at").first()

    if recent_otp:
        elapsed = (timezone.now() - recent_otp.created_at).total_seconds()
        if elapsed < OTP_COOLDOWN_SECONDS:
            # Return the existing OTP instead of creating a new one
            return recent_otp

    # Rate limit: max OTPs per hour
    one_hour_ago = timezone.now() - timezone.timedelta(hours=1)
    recent_count = EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
        created_at__gte=one_hour_ago,
    ).count()

    if recent_count >= OTP_MAX_PER_HOUR:
        raise OTPRateLimitExceeded()

    # Invalidate existing unused OTPs for the same purpose
    EmailOTP.objects.filter(
        user=user,
        purpose=purpose,
        is_used=False,
    ).update(is_used=True)

    # Generate cryptographically secure OTP
    code = "".join(secrets.choice(string.digits) for _ in range(settings.OTP_LENGTH))

    otp = EmailOTP.objects.create(
        user=user,
        code=code,
        purpose=purpose,
        expires_at=timezone.now() + timezone.timedelta(minutes=settings.OTP_EXPIRY_MINUTES),
    )
    return otp


def verify_otp(user, code, purpose="login"):
    """
    Verify an OTP code for the user.
    Returns (success: bool, message: str).
    """
    try:
        otp = EmailOTP.objects.filter(
            user=user,
            purpose=purpose,
            is_used=False,
        ).latest("created_at")
    except EmailOTP.DoesNotExist:
        return False, "No OTP found. Please request a new one."

    if otp.is_expired:
        return False, "OTP has expired. Please request a new one."

    if otp.attempts >= settings.OTP_MAX_ATTEMPTS:
        return False, "Maximum OTP attempts exceeded. Please request a new one."

    if otp.code != code:
        otp.increment_attempts()
        remaining = settings.OTP_MAX_ATTEMPTS - otp.attempts
        return False, f"Invalid OTP. {remaining} attempts remaining."

    otp.mark_used()
    return True, "OTP verified successfully."


class OTPRateLimitExceeded(Exception):
    """Raised when OTP rate limit is exceeded."""
    pass
