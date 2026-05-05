from django.urls import path

from . import views

app_name = "organizations"

urlpatterns = [
    path("create-with-admin/", views.OrganizationCreateWithAdminView.as_view(), name="org-create-with-admin"),
    path("plans/", views.SubscriptionPlanListCreateView.as_view(), name="plan-list-create"),
    path("plans/<int:pk>/", views.SubscriptionPlanDetailView.as_view(), name="plan-detail"),
    path("", views.OrganizationListCreateView.as_view(), name="org-list-create"),
    path("<uuid:pk>/", views.OrganizationDetailView.as_view(), name="org-detail"),
    path(
        "<uuid:pk>/storage/",
        views.OrganizationStorageView.as_view(),
        name="org-storage",
    ),
]
