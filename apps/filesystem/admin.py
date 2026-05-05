from django.contrib import admin
from .models import File, FileActivity, Folder


@admin.register(Folder)
class FolderAdmin(admin.ModelAdmin):
    list_display = ["name", "organization", "parent", "created_by", "is_deleted", "created_at"]
    list_filter = ["organization", "is_deleted"]
    search_fields = ["name"]


@admin.register(File)
class FileAdmin(admin.ModelAdmin):
    list_display = ["name", "organization", "folder", "size", "version", "is_latest", "uploaded_by", "created_at"]
    list_filter = ["organization", "is_latest", "is_deleted", "content_type"]
    search_fields = ["name", "original_name"]


@admin.register(FileActivity)
class FileActivityAdmin(admin.ModelAdmin):
    list_display = ["file", "user", "action", "ip_address", "created_at"]
    list_filter = ["action"]
    search_fields = ["file__name", "user__email"]
