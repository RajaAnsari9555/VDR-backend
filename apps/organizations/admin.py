from django.contrib import admin

from .models import Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "is_active", "storage_percentage", "created_at"]
    list_filter = ["is_active"]
    search_fields = ["name", "slug", "contact_email"]
    readonly_fields = ["id", "storage_used", "created_at", "updated_at"]
    prepopulated_fields = {"slug": ("name",)}
