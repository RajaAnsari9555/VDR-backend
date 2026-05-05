import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from apps.organizations.models import Organization

User = get_user_model()


@pytest.fixture
def api_client():
    """Return an API client."""
    return APIClient()


@pytest.fixture
def organization(db):
    """Create a test organization."""
    return Organization.objects.create(
        name="Test Organization",
        slug="test-org",
        description="A test organization",
        contact_email="admin@test.com",
    )


@pytest.fixture
def admin_user(db, organization):
    """Create an admin user."""
    user = User.objects.create_user(
        email="admin@test.com",
        password="Test@1234",
        first_name="Admin",
        last_name="User",
        organization=organization,
        role="admin",
        is_email_verified=True,
    )
    return user


@pytest.fixture
def partner_user(db, organization):
    """Create a partner user."""
    user = User.objects.create_user(
        email="partner@test.com",
        password="Test@1234",
        first_name="Partner",
        last_name="User",
        organization=organization,
        role="partner",
        is_email_verified=True,
    )
    return user


@pytest.fixture
def viewer_user(db, organization):
    """Create a viewer user."""
    user = User.objects.create_user(
        email="viewer@test.com",
        password="Test@1234",
        first_name="Viewer",
        last_name="User",
        organization=organization,
        role="viewer",
        is_email_verified=True,
    )
    return user


@pytest.fixture
def super_admin(db):
    """Create a super admin user."""
    return User.objects.create_superuser(
        email="superadmin@test.com",
        password="Test@1234",
        first_name="Super",
        last_name="Admin",
    )


@pytest.fixture
def authenticated_client(api_client, admin_user):
    """Return an authenticated API client."""
    api_client.force_authenticate(user=admin_user)
    return api_client


@pytest.fixture
def viewer_client(api_client, viewer_user):
    """Return an authenticated viewer client."""
    api_client.force_authenticate(user=viewer_user)
    return api_client


@pytest.fixture
def super_admin_client(api_client, super_admin):
    """Return an authenticated super admin client."""
    api_client.force_authenticate(user=super_admin)
    return api_client
