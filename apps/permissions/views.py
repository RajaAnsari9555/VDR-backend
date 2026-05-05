from django.contrib.auth import get_user_model
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsOrgAdmin, IsOrgMember
from apps.audit.utils import log_action
from apps.core.utils import get_client_ip
from apps.filesystem.models import File, Folder

from .models import FilePermission, FolderPermission, PermissionGroup, UserFolderPermission
from .serializers import (
    FilePermissionSerializer,
    FolderPermissionSerializer,
    PermissionGroupCreateSerializer,
    PermissionGroupMemberSerializer,
    PermissionGroupSerializer,
    UserFolderPermissionSerializer,
    UserPermissionCheckSerializer,
)
from .services import (
    get_user_permissions_for_file,
    get_user_permissions_for_folder,
    invalidate_permission_cache,
)

User = get_user_model()


class PermissionGroupListCreateView(generics.ListCreateAPIView):
    """List and create permission groups."""
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]
    search_fields = ["name"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return PermissionGroupCreateSerializer
        return PermissionGroupSerializer

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            org_id = self.request.query_params.get("organization")
            if org_id:
                return PermissionGroup.objects.filter(organization_id=org_id)
            return PermissionGroup.objects.all()
        return PermissionGroup.objects.filter(organization=user.organization)

    def perform_create(self, serializer):
        group = serializer.save(organization=self.request.user.organization)
        log_action(
            user=self.request.user, action="permission_group_created",
            resource_type="permission_group", resource_id=str(group.id),
            ip_address=get_client_ip(self.request),
            details={"group_name": group.name},
        )


class PermissionGroupDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Manage individual permission groups."""
    serializer_class = PermissionGroupSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            return PermissionGroup.objects.all()
        return PermissionGroup.objects.filter(organization=user.organization)

    def destroy(self, request, *args, **kwargs):
        group = self.get_object()
        group_name = group.name
        group.delete()
        log_action(
            user=request.user, action="permission_group_deleted",
            resource_type="permission_group", resource_id=str(kwargs["pk"]),
            ip_address=get_client_ip(request),
            details={"group_name": group_name},
        )
        return Response(
            {"success": True, "message": "Permission group deleted.", "data": None, "errors": None},
            status=status.HTTP_200_OK,
        )


class PermissionGroupMembersView(APIView):
    """Add or remove members from a permission group."""
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def post(self, request, pk):
        """Add members to group."""
        serializer = PermissionGroupMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            group = PermissionGroup.objects.get(pk=pk, organization=request.user.organization)
        except PermissionGroup.DoesNotExist:
            return Response(
                {"success": False, "message": "Permission group not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_ids = serializer.validated_data["user_ids"]
        users = User.objects.filter(id__in=user_ids, organization=request.user.organization)
        group.members.add(*users)

        # Invalidate caches
        for uid in user_ids:
            invalidate_permission_cache(user_id=uid)

        log_action(
            user=request.user, action="permission_members_added",
            resource_type="permission_group", resource_id=str(group.id),
            ip_address=get_client_ip(request),
            details={"added_count": users.count()},
        )

        return Response(
            {"success": True, "message": f"{users.count()} members added.", "data": None, "errors": None},
        )

    def delete(self, request, pk):
        """Remove members from group."""
        serializer = PermissionGroupMemberSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            group = PermissionGroup.objects.get(pk=pk, organization=request.user.organization)
        except PermissionGroup.DoesNotExist:
            return Response(
                {"success": False, "message": "Permission group not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )

        user_ids = serializer.validated_data["user_ids"]
        users = User.objects.filter(id__in=user_ids)
        group.members.remove(*users)

        for uid in user_ids:
            invalidate_permission_cache(user_id=uid)

        return Response(
            {"success": True, "message": "Members removed.", "data": None, "errors": None},
        )


class FolderPermissionListCreateView(generics.ListCreateAPIView):
    """Assign permission groups to folders."""
    serializer_class = FolderPermissionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        folder_id = self.request.query_params.get("folder")
        qs = FolderPermission.objects.filter(
            folder__organization=self.request.user.organization,
        )
        if folder_id:
            qs = qs.filter(folder_id=folder_id)
        return qs

    def perform_create(self, serializer):
        fp = serializer.save(granted_by=self.request.user)
        # Fix #9: Invalidate caches for all members of the permission group
        for member in fp.permission_group.members.all():
            invalidate_permission_cache(user_id=member.id, folder_id=fp.folder.id)
        log_action(
            user=self.request.user, action="folder_permission_assigned",
            resource_type="folder_permission", resource_id=str(fp.id),
            ip_address=get_client_ip(self.request),
            details={"folder": fp.folder.name, "group": fp.permission_group.name},
        )


class FolderPermissionDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or remove a folder permission assignment."""
    serializer_class = FolderPermissionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        return FolderPermission.objects.filter(folder__organization=self.request.user.organization)

    def perform_update(self, serializer):
        instance = serializer.save()
        for member in instance.permission_group.members.all():
            invalidate_permission_cache(user_id=member.id, folder_id=instance.folder.id)
        log_action(
            user=self.request.user, action="folder_permission_updated",
            resource_type="folder_permission", resource_id=str(instance.id),
            ip_address=get_client_ip(self.request),
            details={"folder": instance.folder.name, "group": instance.permission_group.name},
        )

    def perform_destroy(self, instance):
        # Fix #9: Invalidate caches for all members before deleting
        for member in instance.permission_group.members.all():
            invalidate_permission_cache(user_id=member.id, folder_id=instance.folder.id)
        instance.delete()


class FilePermissionListCreateView(generics.ListCreateAPIView):
    """Assign permission groups to files."""
    serializer_class = FilePermissionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        file_id = self.request.query_params.get("file")
        qs = FilePermission.objects.filter(
            file__organization=self.request.user.organization,
        )
        if file_id:
            qs = qs.filter(file_id=file_id)
        return qs

    def perform_create(self, serializer):
        fp = serializer.save(granted_by=self.request.user)
        # Fix #9: Invalidate caches for all members of the permission group
        for member in fp.permission_group.members.all():
            invalidate_permission_cache(user_id=member.id, file_id=fp.file.id)
        log_action(
            user=self.request.user, action="file_permission_assigned",
            resource_type="file_permission", resource_id=str(fp.id),
            ip_address=get_client_ip(self.request),
            details={"file": fp.file.name, "group": fp.permission_group.name},
        )


class FilePermissionDeleteView(generics.DestroyAPIView):
    serializer_class = FilePermissionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        return FilePermission.objects.filter(file__organization=self.request.user.organization)

    def perform_destroy(self, instance):
        # Fix #9: Invalidate caches for all members before deleting
        for member in instance.permission_group.members.all():
            invalidate_permission_cache(user_id=member.id, file_id=instance.file.id)
        instance.delete()


class CheckFolderPermissionView(APIView):
    """Check current user's effective permissions on a folder."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get(self, request, folder_id):
        try:
            folder = Folder.objects.get(pk=folder_id, organization=request.user.organization)
        except Folder.DoesNotExist:
            return Response(
                {"success": False, "message": "Folder not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )
        perms = get_user_permissions_for_folder(request.user, folder)
        return Response({"success": True, "message": "", "data": perms, "errors": None})


class CheckFilePermissionView(APIView):
    """Check current user's effective permissions on a file."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get(self, request, file_id):
        try:
            file_obj = File.objects.get(pk=file_id, organization=request.user.organization)
        except File.DoesNotExist:
            return Response(
                {"success": False, "message": "File not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )
        perms = get_user_permissions_for_file(request.user, file_obj)
        return Response({"success": True, "message": "", "data": perms, "errors": None})


class UserFolderPermissionListCreateView(generics.ListCreateAPIView):
    """Assign folder permissions directly to individual users."""
    serializer_class = UserFolderPermissionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        folder_id = self.request.query_params.get("folder")
        qs = UserFolderPermission.objects.filter(
            folder__organization=self.request.user.organization,
        )
        if folder_id:
            qs = qs.filter(folder_id=folder_id)
        return qs

    def perform_create(self, serializer):
        ufp = serializer.save(granted_by=self.request.user)
        invalidate_permission_cache(user_id=ufp.user.id, folder_id=ufp.folder.id)
        log_action(
            user=self.request.user, action="user_folder_permission_assigned",
            resource_type="user_folder_permission", resource_id=str(ufp.id),
            ip_address=get_client_ip(self.request),
            details={"folder": ufp.folder.name, "user": ufp.user.email},
        )


class UserFolderPermissionDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or remove an individual user's folder permission."""
    serializer_class = UserFolderPermissionSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgAdmin]

    def get_queryset(self):
        return UserFolderPermission.objects.filter(
            folder__organization=self.request.user.organization
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        invalidate_permission_cache(user_id=instance.user.id, folder_id=instance.folder.id)
        log_action(
            user=self.request.user, action="user_folder_permission_updated",
            resource_type="user_folder_permission", resource_id=str(instance.id),
            ip_address=get_client_ip(self.request),
            details={"folder": instance.folder.name, "user": instance.user.email},
        )

    def perform_destroy(self, instance):
        invalidate_permission_cache(user_id=instance.user.id, folder_id=instance.folder.id)
        instance.delete()

