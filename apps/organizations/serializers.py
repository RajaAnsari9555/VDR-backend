from rest_framework import serializers

from .models import Organization, SubscriptionPlan

class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = '__all__'


class OrganizationSerializer(serializers.ModelSerializer):
    """Serializer for Organization model."""

    storage_percentage = serializers.ReadOnlyField()
    storage_remaining = serializers.ReadOnlyField()
    plan_details = SubscriptionPlanSerializer(source="plan", read_only=True)

    class Meta:
        model = Organization
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "logo",
            "website",
            "is_active",
            "plan",
            "plan_details",
            "storage_quota",
            "storage_used",
            "storage_percentage",
            "storage_remaining",
            "contact_email",
            "contact_phone",
            "address",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "storage_used", "created_at", "updated_at"]


class OrganizationCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating an organization."""

    class Meta:
        model = Organization
        fields = [
            "name",
            "slug",
            "description",
            "logo",
            "website",
            "contact_email",
            "contact_phone",
            "address",
            "storage_quota",
            "plan",
        ]

    def validate_slug(self, value):
        if Organization.objects.filter(slug=value).exists():
            raise serializers.ValidationError("An organization with this slug already exists.")
        return value


class OrganizationUpdateSerializer(serializers.ModelSerializer):
    """Serializer for updating an organization."""

    class Meta:
        model = Organization
        fields = [
            "name",
            "description",
            "logo",
            "website",
            "contact_email",
            "contact_phone",
            "address",
            "is_active",
            "plan",
        ]
