from rest_framework import serializers
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id", "type", "priority", "title", "message",
            "is_read", "read_at", "resource_type", "resource_id",
            "email_sent", "created_at",
        ]
        read_only_fields = ["id", "type", "priority", "title", "message",
                            "resource_type", "resource_id", "email_sent", "created_at"]
