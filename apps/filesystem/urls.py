from django.urls import path
from . import views

app_name = "filesystem"

urlpatterns = [
    # Folders
    path("folders/", views.FolderListCreateView.as_view(), name="folder-list-create"),
    path("folders/tree/", views.FolderTreeView.as_view(), name="folder-tree"),
    path("folders/<uuid:pk>/", views.FolderDetailView.as_view(), name="folder-detail"),
    path("folders/<uuid:pk>/contents/", views.FolderContentsView.as_view(), name="folder-contents"),
    # Files
    path("files/upload/", views.FileUploadView.as_view(), name="file-upload"),
    path("files/search/", views.FileSearchView.as_view(), name="file-search"),
    path("files/trash/", views.TrashView.as_view(), name="file-trash"),
    path("files/<uuid:pk>/", views.FileDetailView.as_view(), name="file-detail"),
    path("files/<uuid:pk>/download/", views.FileDownloadView.as_view(), name="file-download"),
    path("files/<uuid:pk>/versions/", views.FileVersionsView.as_view(), name="file-versions"),
    path("files/<uuid:pk>/restore/", views.FileRestoreView.as_view(), name="file-restore"),
    path("files/<uuid:pk>/activity/", views.FileActivityListView.as_view(), name="file-activity"),
    # Local file serving (development fallback when MinIO is unavailable)
    path("local-download/<path:file_key>", views.LocalFileDownloadView.as_view(), name="local-download"),
]
