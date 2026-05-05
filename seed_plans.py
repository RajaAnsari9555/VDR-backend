import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "vdr_backend.settings")
django.setup()

from apps.organizations.models import SubscriptionPlan

plans_data = [
    {"name": "Starter", "price_per_month": 9.00, "storage_limit": 10 * 1024**3, "max_users": 3, "max_folders": 5, "is_active": False},
    {"name": "Basic", "price_per_month": 29.00, "storage_limit": 50 * 1024**3, "max_users": 10, "max_folders": 20, "is_active": True},
    {"name": "Professional", "price_per_month": 79.00, "storage_limit": 250 * 1024**3, "max_users": 50, "max_folders": 100, "is_active": True},
    {"name": "Enterprise", "price_per_month": 199.00, "storage_limit": 1000 * 1024**3, "max_users": 500, "max_folders": 500, "is_active": True},
]

for p_data in plans_data:
    plan, created = SubscriptionPlan.objects.update_or_create(
        name=p_data["name"],
        defaults=p_data
    )
    if created:
        print(f"Created plan: {plan.name}")
    else:
        print(f"Updated plan: {plan.name}")
