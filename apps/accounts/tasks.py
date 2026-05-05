import logging

from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail

logger = logging.getLogger(__name__)
User = get_user_model()


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_otp_email(self, user_id, otp_code, purpose):
    """Send OTP email to user."""
    try:
        user = User.objects.get(id=user_id)
        subject_map = {
            "login": "VDR - Login Verification Code",
            "email_verify": "VDR - Email Verification Code",
            "password_reset": "VDR - Password Reset Code",
        }
        subject = subject_map.get(purpose, "VDR - Verification Code")
        message = (
            f"Hello {user.first_name},\n\n"
            f"Your verification code is: {otp_code}\n\n"
            f"This code will expire in {settings.OTP_EXPIRY_MINUTES} minutes.\n"
            f"If you did not request this code, please ignore this email.\n\n"
            f"Best regards,\nVDR Team"
        )
        send_mail(subject=subject, message=message, from_email=settings.DEFAULT_FROM_EMAIL,
                  recipient_list=[user.email], fail_silently=False)
        logger.info(f"OTP email sent to {user.email} for {purpose}")
    except User.DoesNotExist:
        logger.error(f"User {user_id} not found for OTP email")
    except Exception as exc:
        logger.error(f"Failed to send OTP email: {exc}")
        self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_welcome_email(self, user_id):
    """Send welcome email after email verification."""
    try:
        user = User.objects.get(id=user_id)
        message = (
            f"Hello {user.first_name},\n\nWelcome to VDR!\n"
            f"Your email has been verified and your account is now active.\n\n"
            f"Best regards,\nVDR Team"
        )
        send_mail(subject="Welcome to VDR", message=message,
                  from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[user.email],
                  fail_silently=False)
    except Exception as exc:
        logger.error(f"Failed to send welcome email: {exc}")
        self.retry(exc=exc)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_invite_email(self, user_id, temp_password):
    """Send invite email to newly invited user."""
    try:
        user = User.objects.get(id=user_id)
        message = (
            f"Hello {user.first_name},\n\nYou have been invited to join VDR.\n"
            f"Your temporary password is: {temp_password}\n"
            f"Please change your password after your first login.\n\n"
            f"Best regards,\nVDR Team"
        )
        send_mail(subject="VDR - You've Been Invited", message=message,
                  from_email=settings.DEFAULT_FROM_EMAIL, recipient_list=[user.email],
                  fail_silently=False)
    except Exception as exc:
        logger.error(f"Failed to send invite email: {exc}")
        self.retry(exc=exc)
