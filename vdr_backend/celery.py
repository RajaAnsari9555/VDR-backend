import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vdr_backend.settings")

app = Celery("vdr_backend")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Fix #22: Register periodic tasks for Celery Beat
app.conf.beat_schedule = {
    "cleanup-deleted-files": {
        "task": "apps.filesystem.tasks.cleanup_deleted_files",
        "schedule": crontab(hour=2, minute=0),  # Daily at 2 AM
    },
    "cleanup-deleted-folders": {
        "task": "apps.filesystem.tasks.cleanup_deleted_folders",
        "schedule": crontab(hour=2, minute=15),  # Daily at 2:15 AM
    },
    "cleanup-old-audit-logs": {
        "task": "apps.audit.tasks.cleanup_old_audit_logs",
        "schedule": crontab(hour=3, minute=0),  # Daily at 3 AM
    },
}


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
