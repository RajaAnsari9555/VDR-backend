import logging
import os
import uuid

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from rest_framework import generics, parsers, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsOrgAdmin, IsOrgMember
from apps.audit.utils import log_action
from apps.core.exceptions import FileTooLarge, StorageQuotaExceeded
from apps.core.utils import get_client_ip, get_user_agent
from apps.permissions.services import get_user_permissions_for_file, get_user_permissions_for_folder

from .models import File, FileActivity, Folder
from .serializers import (
    FileActivitySerializer,
    FileSerializer,
    FileUploadSerializer,
    FolderCreateSerializer,
    FolderSerializer,
    FolderTreeSerializer,
)
from .storage import (
    calculate_checksum,
    delete_file_from_storage,
    ensure_bucket_exists,
    generate_download_url,
    upload_file_to_storage,
)

logger = logging.getLogger(__name__)


def _check_folder_permission(user, folder, perm_key):
    """Check if user has a specific permission on a folder. Admins always pass."""
    if user.is_super_admin or user.is_admin:
        return True
    perms = get_user_permissions_for_folder(user, folder)
    return perms.get(perm_key, False)


def _check_file_permission(user, file_obj, perm_key):
    """Check if user has a specific permission on a file. Admins always pass."""
    if user.is_super_admin or user.is_admin:
        return True
    perms = get_user_permissions_for_file(user, file_obj)
    return perms.get(perm_key, False)


# =============================================================================
# FOLDER VIEWS
# =============================================================================


class FolderListCreateView(generics.ListCreateAPIView):
    """List and create folders."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]
    filterset_fields = ["parent"]
    search_fields = ["name"]
    ordering_fields = ["name", "created_at"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return FolderCreateSerializer
        return FolderSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Folder.objects.filter(organization=user.organization)
        # Fix #14: Support ?all=true to list all folders
        show_all = self.request.query_params.get("all", "").lower() == "true"
        if not show_all:
            parent = self.request.query_params.get("parent")
            if parent and parent != "root":
                qs = qs.filter(parent_id=parent)
            else:
                qs = qs.filter(parent__isnull=True)
        return qs

    def perform_create(self, serializer):
        folder = serializer.save(
            organization=self.request.user.organization,
            created_by=self.request.user,
        )
        log_action(
            user=self.request.user,
            action="folder_created",
            resource_type="folder",
            resource_id=str(folder.id),
            ip_address=get_client_ip(self.request),
            details={"folder_name": folder.name, "path": folder.full_path},
        )


class FolderDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Retrieve, update, or delete a folder."""
    serializer_class = FolderSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        return Folder.objects.filter(organization=self.request.user.organization)

    def perform_update(self, serializer):
        folder = serializer.instance
        if not _check_folder_permission(self.request.user, folder, "can_edit"):
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You don't have edit permission on this folder.")
        serializer.save()

    def destroy(self, request, *args, **kwargs):
        folder = self.get_object()

        # Fix #6: Enforce delete permission
        if not _check_folder_permission(request.user, folder, "can_delete"):
            return Response(
                {"success": False, "message": "You don't have delete permission.", "data": None, "errors": None},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Collect all folder IDs (current + descendants) for permission cleanup
        descendants = folder.get_descendants()
        all_folder_ids = [folder.id] + [d.id for d in descendants]

        # Count items for response
        subfolder_count = len(descendants)
        file_count = sum(
            f.files.filter(is_deleted=False).count()
            for f in [folder] + descendants
        )

        with transaction.atomic():
            # Clean up all permissions for this folder and descendants
            from apps.permissions.models import FolderPermission, UserFolderPermission
            FolderPermission.objects.filter(folder_id__in=all_folder_ids).delete()
            UserFolderPermission.objects.filter(folder_id__in=all_folder_ids).delete()

            # Soft delete all descendant folders and their files
            for child in descendants:
                for f in child.files.filter(is_deleted=False):
                    f.soft_delete(user=request.user)
                child.soft_delete(user=request.user)
            # Delete files in the current folder
            for file in folder.files.filter(is_deleted=False):
                file.soft_delete(user=request.user)
            folder.soft_delete(user=request.user)

        # Invalidate permission cache
        from apps.permissions.services import _invalidate_all_user_perms
        _invalidate_all_user_perms()

        log_action(
            user=request.user,
            action="folder_deleted",
            resource_type="folder",
            resource_id=str(folder.id),
            ip_address=get_client_ip(request),
            details={"folder_name": folder.name, "subfolders": subfolder_count, "files": file_count},
        )
        return Response(
            {"success": True, "message": "Folder deleted successfully.", "data": {
                "subfolders_deleted": subfolder_count,
                "files_deleted": file_count,
            }, "errors": None},
            status=status.HTTP_200_OK,
        )


class FolderTreeView(generics.ListAPIView):
    """Get full folder tree for the organization."""
    serializer_class = FolderTreeSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        return Folder.objects.filter(
            organization=self.request.user.organization,
            parent__isnull=True,
            is_deleted=False,
        )


class FolderContentsView(APIView):
    """Get contents (subfolders + files) of a folder."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get(self, request, pk):
        try:
            folder = Folder.objects.get(pk=pk, organization=request.user.organization)
        except Folder.DoesNotExist:
            return Response(
                {"success": False, "message": "Folder not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Fix #6: Enforce view permission
        if not _check_folder_permission(request.user, folder, "can_view"):
            return Response(
                {"success": False, "message": "You don't have view permission.", "data": None, "errors": None},
                status=status.HTTP_403_FORBIDDEN,
            )

        subfolders = FolderSerializer(
            folder.children.filter(is_deleted=False), many=True
        ).data
        files = FileSerializer(
            folder.files.filter(is_latest=True, is_deleted=False), many=True
        ).data
        return Response({
            "success": True, "message": "",
            "data": {
                "folder": FolderSerializer(folder).data,
                "subfolders": subfolders,
                "files": files,
                "breadcrumbs": [
                    {"id": str(a.id), "name": a.name} for a in folder.get_ancestors()
                ] + [{"id": str(folder.id), "name": folder.name}],
            },
            "errors": None,
        })


# =============================================================================
# FILE VIEWS
# =============================================================================


class FileUploadView(APIView):
    """Upload a file to a folder. Wrapped in atomic transaction."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]
    parser_classes = [parsers.MultiPartParser, parsers.FormParser]

    def post(self, request):
        serializer = FileUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        uploaded_file = serializer.validated_data["file"]
        folder_id = serializer.validated_data["folder_id"]
        description = serializer.validated_data.get("description", "")

        # Validate file size
        if uploaded_file.size > settings.MAX_FILE_SIZE:
            raise FileTooLarge()

        # Get folder
        try:
            folder = Folder.objects.get(pk=folder_id, organization=request.user.organization)
        except Folder.DoesNotExist:
            return Response(
                {"success": False, "message": "Folder not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Fix #6: Enforce upload permission
        if not _check_folder_permission(request.user, folder, "can_upload"):
            return Response(
                {"success": False, "message": "You don't have upload permission.", "data": None, "errors": None},
                status=status.HTTP_403_FORBIDDEN,
            )

        # Fix #4: Atomic storage quota check using SELECT FOR UPDATE
        org = request.user.organization
        with transaction.atomic():
            from apps.organizations.models import Organization
            locked_org = Organization.objects.select_for_update().get(pk=org.pk)

            if not locked_org.has_storage_space(uploaded_file.size):
                raise StorageQuotaExceeded()

            # Calculate checksum
            checksum = calculate_checksum(uploaded_file)
            ext = os.path.splitext(uploaded_file.name)[1].lower()
            file_key = f"{locked_org.id}/{uuid.uuid4().hex}{ext}"

            # Fix #3 & #20: Upload to MinIO/S3 (ensure bucket exists)
            try:
                ensure_bucket_exists()
                upload_file_to_storage(uploaded_file, file_key, uploaded_file.content_type)
            except Exception as e:
                logger.error(f"MinIO upload failed: {e}")
                return Response(
                    {"success": False, "message": "File upload failed. Please try again.",
                     "data": None, "errors": None},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

            # Check for existing file with same name (versioning)
            existing = File.objects.filter(
                folder=folder, original_name=uploaded_file.name, is_latest=True, is_deleted=False
            ).select_for_update().first()

            version = 1
            parent_file = None
            if existing:
                version = existing.version + 1
                parent_file = existing
                existing.is_latest = False
                existing.save(update_fields=["is_latest", "updated_at"])

                # Fix #15: Soft-delete old versions but DON'T delete from MinIO
                # MinIO cleanup happens in the Celery retention task
                old_versions = File.objects.filter(
                    folder=folder, original_name=uploaded_file.name, is_deleted=False
                ).order_by("-version")[settings.MAX_FILE_VERSIONS:]
                for old_ver in old_versions:
                    old_ver.soft_delete(user=request.user)

            # Create file record
            try:
                file_obj = File.objects.create(
                    name=uploaded_file.name,
                    original_name=uploaded_file.name,
                    description=description,
                    folder=folder,
                    organization=locked_org,
                    file_key=file_key,
                    content_type=uploaded_file.content_type,
                    size=uploaded_file.size,
                    checksum=checksum,
                    extension=ext,
                    version=version,
                    is_latest=True,
                    parent_file=parent_file,
                    uploaded_by=request.user,
                )
            except Exception as e:
                # DB create failed — clean up MinIO orphan
                logger.error(f"File record creation failed: {e}")
                try:
                    delete_file_from_storage(file_key)
                except Exception:
                    logger.error(f"Failed to clean up orphan MinIO file: {file_key}")
                raise

            # Update org storage atomically (Fix #18: prevents negative)
            locked_org.update_storage_used(uploaded_file.size)

        # Track activity (outside transaction for performance)
        FileActivity.objects.create(
            file=file_obj, user=request.user, action="upload",
            ip_address=get_client_ip(request), user_agent=get_user_agent(request),
        )

        log_action(
            user=request.user, action="file_uploaded", resource_type="file",
            resource_id=str(file_obj.id), ip_address=get_client_ip(request),
            details={"file_name": file_obj.name, "size": file_obj.size, "version": version},
        )

        return Response(
            {"success": True, "message": "File uploaded successfully.",
             "data": FileSerializer(file_obj).data, "errors": None},
            status=status.HTTP_201_CREATED,
        )


class FileDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Get, update, or delete a file."""
    serializer_class = FileSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        return File.objects.filter(organization=self.request.user.organization, is_latest=True)

    def retrieve(self, request, *args, **kwargs):
        file_obj = self.get_object()

        # Fix #6: Enforce view permission
        if not _check_file_permission(request.user, file_obj, "can_view"):
            return Response(
                {"success": False, "message": "You don't have view permission.", "data": None, "errors": None},
                status=status.HTTP_403_FORBIDDEN,
            )

        file_obj.increment_view_count()
        FileActivity.objects.create(
            file=file_obj, user=request.user, action="view",
            ip_address=get_client_ip(request), user_agent=get_user_agent(request),
        )
        return super().retrieve(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        file_obj = self.get_object()

        # Fix #6: Enforce delete permission
        if not _check_file_permission(request.user, file_obj, "can_delete"):
            return Response(
                {"success": False, "message": "You don't have delete permission.", "data": None, "errors": None},
                status=status.HTTP_403_FORBIDDEN,
            )

        file_obj.soft_delete(user=request.user)
        log_action(
            user=request.user, action="file_deleted", resource_type="file",
            resource_id=str(file_obj.id), ip_address=get_client_ip(request),
            details={"file_name": file_obj.name},
        )
        return Response(
            {"success": True, "message": "File deleted successfully.", "data": None, "errors": None},
            status=status.HTTP_200_OK,
        )


class FileDownloadView(APIView):
    """Generate presigned download URL for a file."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get(self, request, pk):
        try:
            file_obj = File.objects.get(pk=pk, organization=request.user.organization)
        except File.DoesNotExist:
            return Response(
                {"success": False, "message": "File not found.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )

        # Fix #6: Enforce download permission
        if not _check_file_permission(request.user, file_obj, "can_download"):
            return Response(
                {"success": False, "message": "You don't have download permission.", "data": None, "errors": None},
                status=status.HTTP_403_FORBIDDEN,
            )

        url = generate_download_url(file_obj.file_key)
        file_obj.increment_download_count()
        FileActivity.objects.create(
            file=file_obj, user=request.user, action="download",
            ip_address=get_client_ip(request), user_agent=get_user_agent(request),
        )
        log_action(
            user=request.user, action="file_downloaded", resource_type="file",
            resource_id=str(file_obj.id), ip_address=get_client_ip(request),
            details={"file_name": file_obj.name},
        )
        return Response(
            {"success": True, "message": "", "data": {"download_url": url, "file_name": file_obj.original_name},
             "errors": None},
        )


class FileVersionsView(generics.ListAPIView):
    """List all versions of a file."""
    serializer_class = FileSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        pk = self.kwargs["pk"]
        try:
            file_obj = File.all_objects.get(pk=pk, organization=self.request.user.organization)
        except File.DoesNotExist:
            return File.objects.none()
        return File.all_objects.filter(
            folder=file_obj.folder, original_name=file_obj.original_name,
            organization=self.request.user.organization,
        ).order_by("-version")


class FileSearchView(generics.ListAPIView):
    """Search files using PostgreSQL full-text search."""
    serializer_class = FileSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        query = self.request.query_params.get("q", "")
        if not query:
            return File.objects.none()
        return File.objects.filter(
            organization=self.request.user.organization, is_latest=True, is_deleted=False,
        ).filter(
            Q(name__icontains=query) | Q(description__icontains=query) | Q(original_name__icontains=query)
        )


class FileRestoreView(APIView):
    """Restore a soft-deleted file."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def post(self, request, pk):
        try:
            file_obj = File.all_objects.get(pk=pk, organization=request.user.organization, is_deleted=True)
        except File.DoesNotExist:
            return Response(
                {"success": False, "message": "File not found in trash.", "data": None, "errors": None},
                status=status.HTTP_404_NOT_FOUND,
            )
        file_obj.restore()
        log_action(
            user=request.user, action="file_restored", resource_type="file",
            resource_id=str(file_obj.id), ip_address=get_client_ip(request),
        )
        return Response(
            {"success": True, "message": "File restored successfully.", "data": FileSerializer(file_obj).data,
             "errors": None},
        )


class TrashView(generics.ListAPIView):
    """List soft-deleted files (trash)."""
    serializer_class = FileSerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        return File.all_objects.filter(
            organization=self.request.user.organization, is_deleted=True,
        ).order_by("-deleted_at")


class FileActivityListView(generics.ListAPIView):
    """List activities for a file."""
    serializer_class = FileActivitySerializer
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get_queryset(self):
        pk = self.kwargs["pk"]
        return FileActivity.objects.filter(
            file_id=pk, file__organization=self.request.user.organization,
        )


class LocalFileDownloadView(APIView):
    """Serve files from local storage (development fallback when MinIO is unavailable)."""
    permission_classes = [permissions.IsAuthenticated, IsOrgMember]

    def get(self, request, file_key):
        from .storage import LOCAL_STORAGE_DIR
        file_path = os.path.join(LOCAL_STORAGE_DIR, file_key)
        if not os.path.exists(file_path):
            raise Http404("File not found")
        return FileResponse(
            open(file_path, "rb"),
            as_attachment=True,
            filename=os.path.basename(file_path),
        )

