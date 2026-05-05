from django.contrib import admin
from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "recipient", "type", "priority", "is_read", "email_sent", "created_at"]
    list_filter = ["type", "priority", "is_read", "email_sent"]
    search_fields = ["title", "message", "recipient__email"]
