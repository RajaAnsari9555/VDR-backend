from django.urls import path
from . import views

app_name = "audit"

urlpatterns = [
    path("logs/", views.AuditLogListView.as_view(), name="audit-list"),
    path("logs/<uuid:pk>/", views.AuditLogDetailView.as_view(), name="audit-detail"),
    path("logs/user/<uuid:user_id>/", views.UserAuditLogView.as_view(), name="user-audit"),
]
