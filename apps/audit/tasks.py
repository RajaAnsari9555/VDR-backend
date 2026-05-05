import logging
from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task
def cleanup_old_audit_logs():
    """Delete audit logs older than retention period (90 days)."""
    from .models import AuditLog
    cutoff = timezone.now() - timezone.timedelta(days=settings.AUDIT_RETENTION_DAYS)
    deleted_count, _ = AuditLog.objects.filter(timestamp__lt=cutoff).delete()
    logger.info(f"Cleaned up {deleted_count} audit logs older than {settings.AUDIT_RETENTION_DAYS} days")
