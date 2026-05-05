from django.conf import settings
from django.db import models
from django.db.models import F
from django.db.models.functions import Greatest

from apps.core.models import TimeStampedModel


class SubscriptionPlan(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)
    price_per_month = models.DecimalField(max_digits=10, decimal_places=2, default=0.00)
    storage_limit = models.BigIntegerField(help_text="Storage limit in bytes")
    max_users = models.IntegerField(default=10)
    max_folders = models.IntegerField(default=20)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["price_per_month"]
        verbose_name = "Subscription Plan"
        verbose_name_plural = "Subscription Plans"

    def __str__(self):
        return self.name


class Organization(TimeStampedModel):
    """
    Organization model for multi-tenancy.
    Each organization has isolated data and its own storage quota.
    """

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True)
    logo = models.URLField(blank=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True, db_index=True)
    
    plan = models.ForeignKey(
        SubscriptionPlan, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        related_name="organizations"
    )

    # Storage
    storage_quota = models.BigIntegerField(
        default=settings.ORG_STORAGE_QUOTA,
        help_text="Storage quota in bytes (default: 5 GB)",
    )
    storage_used = models.BigIntegerField(
        default=0,
        help_text="Current storage usage in bytes",
    )

    # Contact
    contact_email = models.EmailField(blank=True)
    contact_phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        verbose_name = "Organization"
        verbose_name_plural = "Organizations"
        indexes = [
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return self.name

    @property
    def storage_percentage(self):
        """Return storage usage as a percentage."""
        if self.storage_quota == 0:
            return 100.0
        return round((self.storage_used / self.storage_quota) * 100, 2)

    @property
    def storage_remaining(self):
        """Return remaining storage in bytes."""
        return max(0, self.storage_quota - self.storage_used)

    def has_storage_space(self, file_size):
        """Check if the organization has enough storage for a file."""
        return (self.storage_used + file_size) <= self.storage_quota

    def update_storage_used(self, delta):
        """
        Update storage usage by delta (positive to increase, negative to decrease).
        Uses F() expression for atomic update.
        Fix #18: Uses Greatest() to prevent storage_used from going below 0.
        """
        Organization.objects.filter(pk=self.pk).update(
            storage_used=Greatest(F("storage_used") + delta, 0)
        )
        self.refresh_from_db()
