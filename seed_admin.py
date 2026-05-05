import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vdr_backend.settings")
django.setup()

from apps.accounts.models import User
from apps.organizations.models import Organization

# 1. Ensure Organization
org, created = Organization.objects.get_or_create(
    slug="Dip001",
    defaults={
        "name": "Dipvision VDR Corporate",
        "description": "Default super admin corporate organization."
    }
)

if created:
    print(f"Created organization: {org.name} ({org.slug})")
else:
    print(f"Organization already exists: {org.name} ({org.slug})")

# 2. Ensure User
email = "akashdasworld2@gmail.com"
password = "admin123"

try:
    user = User.objects.get(email=email)
    print(f"User {email} already exists.")
    user.set_password(password)
    user.is_superuser = True
    user.is_staff = True
    user.is_super_admin = True
    user.organization = org
    user.save()
    print("Updated password and permissions for user.")
except User.DoesNotExist:
    user = User.objects.create_superuser(
        email=email,
        password=password,
        first_name="Super",
        last_name="Admin",
        organization=org
    )
    print(f"Created superuser: {email}")

print("Successfully injected super admin.")
