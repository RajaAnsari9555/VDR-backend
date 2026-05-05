from rest_framework import generics, permissions

from apps.accounts.permissions import IsOrgAdmin

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogListView(generics.ListAPIView):
    """List audit logs for the organization."""
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]
    filterset_fields = ["action", "resource_type", "user"]
    search_fields = ["action", "resource_type", "details"]
    ordering_fields = ["timestamp"]

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            org_id = self.request.query_params.get("organization")
            if org_id:
                return AuditLog.objects.filter(organization_id=org_id)
            return AuditLog.objects.all()
        return AuditLog.objects.filter(organization=user.organization)


class AuditLogDetailView(generics.RetrieveAPIView):
    """Retrieve a single audit log entry."""
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            return AuditLog.objects.all()
        return AuditLog.objects.filter(organization=user.organization)


class UserAuditLogView(generics.ListAPIView):
    """List audit logs for a specific user."""
    serializer_class = AuditLogSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        user_id = self.kwargs["user_id"]
        user = self.request.user
        if user.is_super_admin:
            return AuditLog.objects.filter(user_id=user_id)
        return AuditLog.objects.filter(user_id=user_id, organization=user.organization)
