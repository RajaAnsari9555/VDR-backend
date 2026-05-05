from django.contrib import admin
from .models import FilePermission, FolderPermission, PermissionGroup


@admin.register(PermissionGroup)
class PermissionGroupAdmin(admin.ModelAdmin):
    list_display = ["name", "organization", "can_view", "can_upload", "can_download", "can_edit", "can_delete"]
    list_filter = ["organization"]
    search_fields = ["name"]
    filter_horizontal = ["members"]


@admin.register(FolderPermission)
class FolderPermissionAdmin(admin.ModelAdmin):
    list_display = ["folder", "permission_group", "inherit", "granted_by", "created_at"]
    list_filter = ["inherit"]


@admin.register(FilePermission)
class FilePermissionAdmin(admin.ModelAdmin):
    list_display = ["file", "permission_group", "granted_by", "created_at"]
