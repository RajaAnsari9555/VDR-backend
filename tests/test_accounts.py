import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status

User = get_user_model()


@pytest.mark.django_db
class TestRegistration:
    """Test user registration."""

    def test_register_success(self, api_client):
        url = reverse("accounts:register")
        data = {
            "email": "newuser@test.com",
            "first_name": "New",
            "last_name": "User",
            "password": "Test@12345",
            "password_confirm": "Test@12345",
        }
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_201_CREATED
        assert User.objects.filter(email="newuser@test.com").exists()

    def test_register_password_mismatch(self, api_client):
        url = reverse("accounts:register")
        data = {
            "email": "newuser@test.com",
            "first_name": "New",
            "last_name": "User",
            "password": "Test@12345",
            "password_confirm": "Different@123",
        }
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_duplicate_email(self, api_client, admin_user):
        url = reverse("accounts:register")
        data = {
            "email": admin_user.email,
            "first_name": "New",
            "last_name": "User",
            "password": "Test@12345",
            "password_confirm": "Test@12345",
        }
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_register_weak_password(self, api_client):
        url = reverse("accounts:register")
        data = {
            "email": "weak@test.com",
            "first_name": "Weak",
            "last_name": "User",
            "password": "weak",
            "password_confirm": "weak",
        }
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestLogin:
    """Test user login."""

    def test_login_success(self, api_client, admin_user):
        url = reverse("accounts:login")
        data = {"email": admin_user.email, "password": "Test@1234"}
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_200_OK
        assert "access" in response.data

    def test_login_wrong_password(self, api_client, admin_user):
        url = reverse("accounts:login")
        data = {"email": admin_user.email, "password": "WrongPass@1"}
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_login_unverified_email(self, api_client, organization):
        user = User.objects.create_user(
            email="unverified@test.com",
            password="Test@1234",
            first_name="Unverified",
            last_name="User",
            organization=organization,
            is_email_verified=False,
        )
        url = reverse("accounts:login")
        data = {"email": user.email, "password": "Test@1234"}
        response = api_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestProfile:
    """Test profile endpoints."""

    def test_get_profile(self, authenticated_client, admin_user):
        url = reverse("accounts:profile")
        response = authenticated_client.get(url)
        assert response.status_code == status.HTTP_200_OK

    def test_update_profile(self, authenticated_client):
        url = reverse("accounts:profile")
        data = {"first_name": "Updated", "last_name": "Name"}
        response = authenticated_client.patch(url, data, format="json")
        assert response.status_code == status.HTTP_200_OK

    def test_unauthenticated_profile(self, api_client):
        url = reverse("accounts:profile")
        response = api_client.get(url)
        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestChangePassword:
    """Test password change."""

    def test_change_password_success(self, authenticated_client, admin_user):
        url = reverse("accounts:change-password")
        data = {
            "old_password": "Test@1234",
            "new_password": "NewTest@5678",
            "new_password_confirm": "NewTest@5678",
        }
        response = authenticated_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_200_OK

    def test_change_password_wrong_old(self, authenticated_client):
        url = reverse("accounts:change-password")
        data = {
            "old_password": "WrongOld@1234",
            "new_password": "NewTest@5678",
            "new_password_confirm": "NewTest@5678",
        }
        response = authenticated_client.post(url, data, format="json")
        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestUserManagement:
    """Test user management (admin)."""

    def test_list_users(self, authenticated_client):
        url = reverse("accounts:user-list")
        response = authenticated_client.get(url)
        assert response.status_code == status.HTTP_200_OK

    def test_list_users_viewer_denied(self, viewer_client):
        url = reverse("accounts:user-list")
        response = viewer_client.get(url)
        assert response.status_code == status.HTTP_403_FORBIDDEN
