from rest_framework import serializers
from django.contrib.auth import get_user_model
from .models import FilePermission, FolderPermission, PermissionGroup, UserFolderPermission

User = get_user_model()


class PermissionGroupSerializer(serializers.ModelSerializer):
    members_count = serializers.SerializerMethodField()
    members_list = serializers.SerializerMethodField()

    class Meta:
        model = PermissionGroup
        fields = [
            "id", "name", "description", "organization",
            "can_view", "can_upload", "can_download", "can_edit", "can_delete",
            "members_count", "members_list", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "organization", "created_at", "updated_at"]

    def get_members_count(self, obj):
        return obj.members.count()

    def get_members_list(self, obj):
        return [{"id": str(m.id), "email": m.email, "name": m.full_name} for m in obj.members.all()[:10]]


class PermissionGroupCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = PermissionGroup
        fields = ["name", "description", "can_view", "can_upload", "can_download", "can_edit", "can_delete"]


class PermissionGroupMemberSerializer(serializers.Serializer):
    user_ids = serializers.ListField(child=serializers.UUIDField(), required=True)


class FolderPermissionSerializer(serializers.ModelSerializer):
    permission_group_name = serializers.SerializerMethodField()
    folder_name = serializers.SerializerMethodField()

    class Meta:
        model = FolderPermission
        fields = [
            "id", "folder", "folder_name", "permission_group", "permission_group_name",
            "inherit", "granted_by", "created_at",
        ]
        read_only_fields = ["id", "granted_by", "created_at"]

    def get_permission_group_name(self, obj):
        return obj.permission_group.name

    def get_folder_name(self, obj):
        return obj.folder.name


class FilePermissionSerializer(serializers.ModelSerializer):
    permission_group_name = serializers.SerializerMethodField()
    file_name = serializers.SerializerMethodField()

    class Meta:
        model = FilePermission
        fields = [
            "id", "file", "file_name", "permission_group", "permission_group_name",
            "granted_by", "created_at",
        ]
        read_only_fields = ["id", "granted_by", "created_at"]

    def get_permission_group_name(self, obj):
        return obj.permission_group.name

    def get_file_name(self, obj):
        return obj.file.name


class UserPermissionCheckSerializer(serializers.Serializer):
    can_view = serializers.BooleanField()
    can_upload = serializers.BooleanField()
    can_download = serializers.BooleanField()
    can_edit = serializers.BooleanField()
    can_delete = serializers.BooleanField()


class UserFolderPermissionSerializer(serializers.ModelSerializer):
    user_email = serializers.SerializerMethodField()
    user_name = serializers.SerializerMethodField()
    folder_name = serializers.SerializerMethodField()

    class Meta:
        model = UserFolderPermission
        fields = [
            "id", "folder", "folder_name", "user", "user_email", "user_name",
            "can_view", "can_download", "can_download_original",
            "can_share", "can_upload", "can_delete", "can_copy", "can_move",
            "inherit", "granted_by", "created_at",
        ]
        read_only_fields = ["id", "granted_by", "created_at"]

    def get_user_email(self, obj):
        return obj.user.email

    def get_user_name(self, obj):
        return obj.user.full_name

    def get_folder_name(self, obj):
        return obj.folder.name
