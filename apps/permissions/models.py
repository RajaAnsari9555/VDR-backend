from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class PermissionGroup(TimeStampedModel):
    """
    Group-based RBAC permission model.
    Defines a set of permissions for folders/files.
    """

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="permission_groups",
    )

    # Permissions
    can_view = models.BooleanField(default=False)
    can_upload = models.BooleanField(default=False)
    can_download = models.BooleanField(default=False)
    can_edit = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)

    # Members
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="permission_groups",
        blank=True,
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Permission Group"
        verbose_name_plural = "Permission Groups"
        unique_together = ["name", "organization"]

    def __str__(self):
        return f"{self.name} ({self.organization.name})"


class FolderPermission(TimeStampedModel):
    """
    Assign a permission group to a folder.
    Permissions cascade to child folders and files unless overridden.
    """

    folder = models.ForeignKey(
        "filesystem.Folder",
        on_delete=models.CASCADE,
        related_name="folder_permissions",
    )
    permission_group = models.ForeignKey(
        PermissionGroup,
        on_delete=models.CASCADE,
        related_name="folder_assignments",
    )
    inherit = models.BooleanField(
        default=True,
        help_text="If true, permissions cascade to child folders and files.",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="granted_folder_permissions",
    )

    class Meta:
        unique_together = ["folder", "permission_group"]
        verbose_name = "Folder Permission"
        verbose_name_plural = "Folder Permissions"
        indexes = [
            models.Index(fields=["folder", "permission_group"]),
        ]

    def __str__(self):
        return f"{self.permission_group.name} -> {self.folder.name}"


class FilePermission(TimeStampedModel):
    """
    Assign a permission group to a specific file (override folder permissions).
    """

    file = models.ForeignKey(
        "filesystem.File",
        on_delete=models.CASCADE,
        related_name="file_permissions",
    )
    permission_group = models.ForeignKey(
        PermissionGroup,
        on_delete=models.CASCADE,
        related_name="file_assignments",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="granted_file_permissions",
    )

    class Meta:
        unique_together = ["file", "permission_group"]
        verbose_name = "File Permission"
        verbose_name_plural = "File Permissions"
        indexes = [
            models.Index(fields=["file", "permission_group"]),
        ]

    def __str__(self):
        return f"{self.permission_group.name} -> {self.file.name}"


class UserFolderPermission(TimeStampedModel):
    """
    Assign folder permissions directly to an individual user
    (as opposed to going through a PermissionGroup).
    """

    folder = models.ForeignKey(
        "filesystem.Folder",
        on_delete=models.CASCADE,
        related_name="user_folder_permissions",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="direct_folder_permissions",
    )

    # Granular permissions
    can_view = models.BooleanField(default=True)
    can_download = models.BooleanField(default=False)
    can_download_original = models.BooleanField(default=False)
    can_share = models.BooleanField(default=False)
    can_upload = models.BooleanField(default=False)
    can_delete = models.BooleanField(default=False)
    can_copy = models.BooleanField(default=False)
    can_move = models.BooleanField(default=False)

    inherit = models.BooleanField(
        default=True,
        help_text="If true, permissions cascade to child folders and files.",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="granted_user_folder_permissions",
    )

    class Meta:
        unique_together = ["folder", "user"]
        verbose_name = "User Folder Permission"
        verbose_name_plural = "User Folder Permissions"
        indexes = [
            models.Index(fields=["folder", "user"]),
        ]

    def __str__(self):
        return f"{self.user.email} -> {self.folder.name}"

