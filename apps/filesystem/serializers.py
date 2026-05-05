from rest_framework import serializers
from .models import File, FileActivity, Folder


class FolderSerializer(serializers.ModelSerializer):
    """Serializer for Folder model."""
    full_path = serializers.ReadOnlyField()
    depth = serializers.ReadOnlyField()
    children_count = serializers.SerializerMethodField()
    files_count = serializers.SerializerMethodField()
    created_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Folder
        fields = [
            "id", "name", "description", "organization", "parent",
            "full_path", "depth", "children_count", "files_count",
            "created_by", "created_by_name", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "organization", "created_by", "created_at", "updated_at"]

    def get_children_count(self, obj):
        return obj.children.count()

    def get_files_count(self, obj):
        return obj.files.filter(is_latest=True).count()

    def get_created_by_name(self, obj):
        return obj.created_by.full_name if obj.created_by else None


class FolderCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Folder
        fields = ["name", "description", "parent"]

    def validate(self, attrs):
        request = self.context.get("request")
        org = request.user.organization
        parent = attrs.get("parent")
        if parent and parent.organization != org:
            raise serializers.ValidationError({"parent": "Parent folder must belong to your organization."})
        name = attrs.get("name")
        if Folder.objects.filter(name=name, parent=parent, organization=org, is_deleted=False).exists():
            raise serializers.ValidationError({"name": "A folder with this name already exists in this location."})
        return attrs


class FolderTreeSerializer(serializers.ModelSerializer):
    """Recursive folder tree serializer."""
    children = serializers.SerializerMethodField()
    files_count = serializers.SerializerMethodField()

    class Meta:
        model = Folder
        fields = ["id", "name", "children", "files_count"]

    def get_children(self, obj):
        children = obj.children.filter(is_deleted=False)
        return FolderTreeSerializer(children, many=True).data

    def get_files_count(self, obj):
        return obj.files.filter(is_latest=True, is_deleted=False).count()


class FileSerializer(serializers.ModelSerializer):
    """Serializer for File model."""
    full_path = serializers.ReadOnlyField()
    uploaded_by_name = serializers.SerializerMethodField()
    folder_name = serializers.SerializerMethodField()
    size_display = serializers.SerializerMethodField()

    class Meta:
        model = File
        fields = [
            "id", "name", "original_name", "description", "folder", "folder_name",
            "content_type", "size", "size_display", "extension", "checksum",
            "version", "is_latest", "full_path",
            "uploaded_by", "uploaded_by_name",
            "view_count", "download_count",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "file_key", "content_type", "size", "checksum", "extension",
            "version", "is_latest", "uploaded_by", "view_count", "download_count",
            "created_at", "updated_at",
        ]

    def get_uploaded_by_name(self, obj):
        return obj.uploaded_by.full_name if obj.uploaded_by else None

    def get_folder_name(self, obj):
        return obj.folder.name if obj.folder else None

    def get_size_display(self, obj):
        size = obj.size
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"


class FileUploadSerializer(serializers.Serializer):
    """Serializer for file upload."""
    file = serializers.FileField()
    folder_id = serializers.UUIDField()
    description = serializers.CharField(required=False, allow_blank=True, default="")


class FileActivitySerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    file_name = serializers.SerializerMethodField()

    class Meta:
        model = FileActivity
        fields = ["id", "file", "file_name", "user", "user_name", "action", "ip_address", "created_at"]

    def get_user_name(self, obj):
        return obj.user.full_name if obj.user else None

    def get_file_name(self, obj):
        return obj.file.name if obj.file else None
