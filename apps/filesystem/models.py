import os
import uuid

from django.conf import settings
from django.contrib.postgres.search import SearchVectorField
from django.db import models

from apps.core.models import SoftDeleteModel, TimeStampedModel


def file_upload_path(instance, filename):
    """Generate upload path: org_id/year/month/uuid_filename"""
    ext = os.path.splitext(filename)[1]
    new_filename = f"{uuid.uuid4().hex}{ext}"
    org_id = str(instance.folder.organization_id) if instance.folder else "orphan"
    return f"{org_id}/{new_filename}"


class Folder(SoftDeleteModel):
    """
    Folder model for organizing files.
    Supports nested folder structure via parent FK.
    """

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="folders",
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_folders",
    )
    # Cached path for performance (avoids N+1 on parent traversal)
    cached_path = models.CharField(max_length=2000, blank=True, default="")

    class Meta:
        ordering = ["name"]
        verbose_name = "Folder"
        verbose_name_plural = "Folders"
        # Fix #11: Include is_deleted in constraint so soft-deleted names don't conflict
        constraints = [
            models.UniqueConstraint(
                fields=["name", "parent", "organization"],
                condition=models.Q(is_deleted=False),
                name="unique_active_folder_name",
            ),
        ]
        indexes = [
            models.Index(fields=["organization", "parent"]),
        ]

    def __str__(self):
        return self.full_path

    @property
    def full_path(self):
        """Get the full path of the folder (uses cache when available)."""
        if self.cached_path:
            return self.cached_path
        return self._compute_path()

    def _compute_path(self):
        """Compute the full path by walking up the parent chain."""
        parts = [self.name]
        parent = self.parent
        seen = set()  # Prevent infinite loops
        while parent and parent.pk not in seen:
            seen.add(parent.pk)
            parts.insert(0, parent.name)
            parent = parent.parent
        return "/".join(parts)

    @property
    def depth(self):
        """Get the depth of the folder in the tree."""
        if self.cached_path:
            return self.cached_path.count("/")
        depth = 0
        parent = self.parent
        seen = set()
        while parent and parent.pk not in seen:
            seen.add(parent.pk)
            depth += 1
            parent = parent.parent
        return depth

    def get_ancestors(self):
        """Get all ancestor folders."""
        ancestors = []
        parent = self.parent
        seen = set()
        while parent and parent.pk not in seen:
            seen.add(parent.pk)
            ancestors.insert(0, parent)
            parent = parent.parent
        return ancestors

    def get_descendants(self):
        """
        Get all descendant folders using iterative approach.
        Fix #12: Avoids deep recursion, uses prefetch for efficiency.
        """
        descendants = []
        queue = list(self.children.filter(is_deleted=False).only("id", "name"))
        while queue:
            current = queue.pop(0)
            descendants.append(current)
            children = list(current.children.filter(is_deleted=False).only("id", "name"))
            queue.extend(children)
        return descendants

    def save(self, *args, **kwargs):
        """Update cached_path on save."""
        self.cached_path = self._compute_path()
        super().save(*args, **kwargs)


class File(SoftDeleteModel):
    """
    File model with versioning support.
    """

    name = models.CharField(max_length=255)
    original_name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    folder = models.ForeignKey(
        Folder,
        on_delete=models.CASCADE,
        related_name="files",
    )
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="files",
    )

    # File metadata
    file_key = models.CharField(max_length=500, help_text="S3/MinIO object key")
    content_type = models.CharField(max_length=255)
    size = models.BigIntegerField(help_text="File size in bytes")
    checksum = models.CharField(max_length=64, blank=True, help_text="SHA-256 checksum")
    extension = models.CharField(max_length=20, blank=True)

    # Versioning
    version = models.PositiveIntegerField(default=1)
    is_latest = models.BooleanField(default=True, db_index=True)
    parent_file = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="versions",
    )

    # Ownership
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="uploaded_files",
    )

    # Analytics
    view_count = models.PositiveIntegerField(default=0)
    download_count = models.PositiveIntegerField(default=0)

    # Full-text search
    search_vector = SearchVectorField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "File"
        verbose_name_plural = "Files"
        indexes = [
            models.Index(fields=["organization", "folder"]),
            models.Index(fields=["organization", "is_latest"]),
            models.Index(fields=["name"]),
        ]

    def __str__(self):
        return f"{self.name} (v{self.version})"

    @property
    def full_path(self):
        """Get the full path including folder path."""
        return f"{self.folder.full_path}/{self.name}"

    def increment_view_count(self):
        """Atomically increment view count."""
        from django.db.models import F
        File.objects.filter(pk=self.pk).update(view_count=F("view_count") + 1)

    def increment_download_count(self):
        """Atomically increment download count."""
        from django.db.models import F
        File.objects.filter(pk=self.pk).update(download_count=F("download_count") + 1)


class FileActivity(TimeStampedModel):
    """Track file activities (views, downloads)."""

    class Action(models.TextChoices):
        VIEW = "view", "Viewed"
        DOWNLOAD = "download", "Downloaded"
        UPLOAD = "upload", "Uploaded"
        UPDATE = "update", "Updated"
        DELETE = "delete", "Deleted"
        RESTORE = "restore", "Restored"

    file = models.ForeignKey(File, on_delete=models.CASCADE, related_name="activities")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="file_activities",
    )
    action = models.CharField(max_length=20, choices=Action.choices)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "File Activity"
        verbose_name_plural = "File Activities"
