import pytest
from django.urls import reverse
from rest_framework import status

from apps.permissions.models import PermissionGroup


@pytest.mark.django_db
class TestPermissionGroups:
    """Test permission group management."""

    def test_create_permission_group(self, authenticated_client, organization):
        url = reverse("permissions:group-list-create")
        data = {
            "name": "Editors",
            "description": "Can edit files",
            "can_view": True,
            "can_upload": True,
            "can_download": True,
            "can_edit": True,
            "can_delete": False,
        }
        response = authenticated_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert PermissionGroup.objects.filter(name="Editors").exists()

    def test_list_permission_groups(self, authenticated_client, organization):
        PermissionGroup.objects.create(
            name="Viewers",
            organization=organization,
            can_view=True,
        )
        url = reverse("permissions:group-list-create")
        response = authenticated_client.get(url)
        assert response.status_code == status.HTTP_200_OK

    def test_viewer_cannot_create_group(self, viewer_client):
        url = reverse("permissions:group-list-create")
        data = {"name": "Test", "can_view": True}
        response = viewer_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_delete_permission_group(self, authenticated_client, organization):
        group = PermissionGroup.objects.create(
            name="Temp Group",
            organization=organization,
        )
        url = reverse("permissions:group-detail", kwargs={"pk": group.id})
        response = authenticated_client.delete(url)
        assert response.status_code == status.HTTP_200_OK
        assert not PermissionGroup.objects.filter(pk=group.id).exists()
