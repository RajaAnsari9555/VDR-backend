from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.organizations.models import Organization

User = get_user_model()


class Command(BaseCommand):
    help = "Set up initial data: create default org and super admin"

    def add_arguments(self, parser):
        parser.add_argument("--email", type=str, default="admin@vdr.com")
        parser.add_argument("--password", type=str, default="Admin@1234")
        parser.add_argument("--org-name", type=str, default="Default Organization")

    def handle(self, *args, **options):
        email = options["email"]
        password = options["password"]
        org_name = options["org_name"]

        # Create default organization
        org, org_created = Organization.objects.get_or_create(
            slug="default-org",
            defaults={
                "name": org_name,
                "description": "Default organization",
                "contact_email": email,
            },
        )
        if org_created:
            self.stdout.write(self.style.SUCCESS(f"Created organization: {org_name}"))
        else:
            self.stdout.write(f"Organization '{org_name}' already exists")

        # Create super admin
        if not User.objects.filter(email=email).exists():
            user = User.objects.create_superuser(
                email=email,
                password=password,
                first_name="Super",
                last_name="Admin",
            )
            user.organization = org
            user.save(update_fields=["organization"])
            self.stdout.write(self.style.SUCCESS(f"Created super admin: {email}"))
        else:
            self.stdout.write(f"User '{email}' already exists")

        self.stdout.write(self.style.SUCCESS("Initial setup complete!"))
