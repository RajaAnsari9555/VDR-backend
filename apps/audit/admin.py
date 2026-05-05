from django.contrib import admin
from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["user", "action", "resource_type", "ip_address", "timestamp"]
    list_filter = ["action", "resource_type", "organization"]
    search_fields = ["user__email", "action", "resource_type"]
    readonly_fields = ["id", "user", "organization", "action", "resource_type", "resource_id",
                       "ip_address", "user_agent", "details", "timestamp"]
    date_hierarchy = "timestamp"
