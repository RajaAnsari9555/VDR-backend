from django.urls import path
from . import views

app_name = "permissions"

urlpatterns = [
    # Permission Groups
    path("groups/", views.PermissionGroupListCreateView.as_view(), name="group-list-create"),
    path("groups/<uuid:pk>/", views.PermissionGroupDetailView.as_view(), name="group-detail"),
    path("groups/<uuid:pk>/members/", views.PermissionGroupMembersView.as_view(), name="group-members"),
    # Folder Permissions
    path("folders/", views.FolderPermissionListCreateView.as_view(), name="folder-perm-list-create"),
    path("folders/<uuid:pk>/", views.FolderPermissionDetailView.as_view(), name="folder-perm-detail"),
    # File Permissions
    path("files/", views.FilePermissionListCreateView.as_view(), name="file-perm-list-create"),
    path("files/<uuid:pk>/", views.FilePermissionDeleteView.as_view(), name="file-perm-delete"),
    # User Folder Permissions (individual member)
    path("user-folders/", views.UserFolderPermissionListCreateView.as_view(), name="user-folder-perm-list-create"),
    path("user-folders/<uuid:pk>/", views.UserFolderPermissionDetailView.as_view(), name="user-folder-perm-detail"),
    # Permission Checks
    path("check/folder/<uuid:folder_id>/", views.CheckFolderPermissionView.as_view(), name="check-folder-perm"),
    path("check/file/<uuid:file_id>/", views.CheckFilePermissionView.as_view(), name="check-file-perm"),
]
