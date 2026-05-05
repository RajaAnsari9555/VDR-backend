import logging
from celery import shared_task
from django.conf import settings
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task
def cleanup_deleted_files():
    """Permanently delete files that have been in trash longer than retention period."""
    from .models import File
    from .storage import delete_file_from_storage

    cutoff = timezone.now() - timezone.timedelta(days=settings.SOFT_DELETE_RETENTION_DAYS)
    expired_files = File.all_objects.filter(is_deleted=True, deleted_at__lt=cutoff)

    count = 0
    for file_obj in expired_files:
        try:
            delete_file_from_storage(file_obj.file_key)
            file_obj.organization.update_storage_used(-file_obj.size)
            file_obj.delete()
            count += 1
        except Exception as e:
            logger.error(f"Failed to permanently delete file {file_obj.id}: {e}")

    logger.info(f"Permanently deleted {count} expired files")


@shared_task
def cleanup_deleted_folders():
    """Permanently delete folders past retention."""
    from .models import Folder
    cutoff = timezone.now() - timezone.timedelta(days=settings.SOFT_DELETE_RETENTION_DAYS)
    deleted = Folder.all_objects.filter(is_deleted=True, deleted_at__lt=cutoff).delete()
    logger.info(f"Permanently deleted {deleted[0]} expired folders")
