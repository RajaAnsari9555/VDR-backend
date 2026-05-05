import logging
from celery import shared_task
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail

from .models import Notification

logger = logging.getLogger(__name__)
User = get_user_model()


def create_notification(recipient, notification_type, title, message, priority="medium",
                        organization=None, resource_type="", resource_id="", send_email=True):
    """Create a notification and optionally send email."""
    notification = Notification.objects.create(
        recipient=recipient,
        organization=organization or getattr(recipient, "organization", None),
        type=notification_type,
        priority=priority,
        title=title,
        message=message,
        resource_type=resource_type,
        resource_id=resource_id,
    )

    if send_email:
        send_notification_email.delay(str(notification.id))

    return notification


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_notification_email(self, notification_id):
    """Send email for a notification."""
    try:
        notification = Notification.objects.select_related("recipient").get(id=notification_id)
        send_mail(
            subject=f"VDR - {notification.title}",
            message=notification.message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[notification.recipient.email],
            fail_silently=False,
        )
        notification.email_sent = True
        notification.save(update_fields=["email_sent"])
    except Notification.DoesNotExist:
        logger.error(f"Notification {notification_id} not found")
    except Exception as exc:
        logger.error(f"Failed to send notification email: {exc}")
        self.retry(exc=exc)
