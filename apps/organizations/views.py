from rest_framework import generics, permissions, status
from rest_framework.response import Response

from apps.accounts.permissions import IsOrgAdmin, IsSuperAdmin

from .models import Organization, SubscriptionPlan
from .serializers import (
    OrganizationCreateSerializer,
    OrganizationSerializer,
    OrganizationUpdateSerializer,
    SubscriptionPlanSerializer,
)
from django.contrib.auth import get_user_model
from django.db import transaction

User = get_user_model()


class OrganizationListCreateView(generics.ListCreateAPIView):
    """
    GET: List organizations (super admin sees all, org admin sees own).
    POST: Create organization (super admin only).
    """

    serializer_class = OrganizationSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated(), IsSuperAdmin()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            return Organization.objects.all()
        if user.organization:
            return Organization.objects.filter(pk=user.organization.pk)
        return Organization.objects.none()

    def get_serializer_class(self):
        if self.request.method == "POST":
            return OrganizationCreateSerializer
        return OrganizationSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = serializer.save()
        return Response(
            {
                "success": True,
                "message": "Organization created successfully.",
                "data": OrganizationSerializer(org).data,
                "errors": None,
            },
            status=status.HTTP_201_CREATED,
        )


class OrganizationDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET: Retrieve organization detail.
    PUT/PATCH: Update organization (super admin or org admin).
    DELETE: Deactivate organization (super admin only).
    """

    serializer_class = OrganizationSerializer
    lookup_field = "pk"

    def get_permissions(self):
        if self.request.method == "DELETE":
            return [permissions.IsAuthenticated(), IsSuperAdmin()]
        if self.request.method in ("PUT", "PATCH"):
            return [permissions.IsAuthenticated(), IsOrgAdmin()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if user.is_super_admin:
            return Organization.objects.all()
        if user.organization:
            return Organization.objects.filter(pk=user.organization.pk)
        return Organization.objects.none()

    def get_serializer_class(self):
        if self.request.method in ("PUT", "PATCH"):
            return OrganizationUpdateSerializer
        return OrganizationSerializer

    def destroy(self, request, *args, **kwargs):
        """Soft-deactivate organization instead of deleting."""
        org = self.get_object()
        org.is_active = False
        org.save(update_fields=["is_active", "updated_at"])
        return Response(
            {
                "success": True,
                "message": "Organization deactivated successfully.",
                "data": None,
                "errors": None,
            },
            status=status.HTTP_200_OK,
        )


class OrganizationStorageView(generics.RetrieveAPIView):
    """Get storage usage details for an organization."""

    serializer_class = OrganizationSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        user = self.request.user
        if user.is_super_admin:
            return Organization.objects.get(pk=self.kwargs["pk"])
        return user.organization

    def retrieve(self, request, *args, **kwargs):
        org = self.get_object()

        # Fix #7: Handle null organization
        if org is None:
            return Response(
                {
                    "success": False,
                    "message": "You are not associated with any organization.",
                    "data": None,
                    "errors": None,
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "success": True,
                "message": "",
                "data": {
                    "organization": org.name,
                    "storage_quota": org.storage_quota,
                    "storage_used": org.storage_used,
                    "storage_remaining": org.storage_remaining,
                    "storage_percentage": org.storage_percentage,
                },
                "errors": None,
            }
        )

class SubscriptionPlanListCreateView(generics.ListCreateAPIView):
    serializer_class = SubscriptionPlanSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated(), IsSuperAdmin()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        return SubscriptionPlan.objects.all()

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        plan = serializer.save()
        return Response(
            {
                "success": True,
                "message": "Plan created successfully.",
                "data": SubscriptionPlanSerializer(plan).data,
                "errors": None,
            },
            status=status.HTTP_201_CREATED,
        )


class SubscriptionPlanDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = SubscriptionPlanSerializer
    queryset = SubscriptionPlan.objects.all()

    def get_permissions(self):
        if self.request.method in ("PUT", "PATCH", "DELETE"):
            return [permissions.IsAuthenticated(), IsSuperAdmin()]
        return [permissions.IsAuthenticated()]

class OrganizationCreateWithAdminView(generics.CreateAPIView):
    permission_classes = [permissions.IsAuthenticated, IsSuperAdmin]
    
    @transaction.atomic
    def post(self, request, *args, **kwargs):
        # 1. Create Organization
        org_data = {
            "name": request.data.get("companyName"),
            "slug": request.data.get("corporateId"),
            "contact_email": request.data.get("email"),
            "contact_phone": request.data.get("phone"),
        }
        plan_id = request.data.get("plan_id")
        
        # Manually validate and create org
        org_serializer = OrganizationCreateSerializer(data=org_data)
        org_serializer.is_valid(raise_exception=True)
        org = org_serializer.save()
        
        if plan_id:
            try:
                plan = SubscriptionPlan.objects.get(id=plan_id)
                org.plan = plan
                org.storage_quota = plan.storage_limit
                org.save()
            except SubscriptionPlan.DoesNotExist:
                pass

        # 2. Create Admin User
        email = request.data.get("email")
        password = request.data.get("password")
        admin_name = request.data.get("adminName", "")
        
        # split name
        first_name = admin_name
        last_name = ""
        if " " in admin_name:
            parts = admin_name.split(" ", 1)
            first_name = parts[0]
            last_name = parts[1]

        if User.objects.filter(email=email.lower()).exists():
            # If user exists, just link them and make them admin
            user = User.objects.get(email=email.lower())
            user.organization = org
            user.role = "admin"
            user.save()
        else:
            user = User.objects.create_user(
                email=email.lower(),
                password=password,
                first_name=first_name,
                last_name=last_name,
                role="admin",
                organization=org,
                is_email_verified=True,
                is_active=True
            )
            
        return Response({
            "success": True,
            "message": "Company and Admin created successfully.",
            "data": OrganizationSerializer(org).data,
            "errors": None
        }, status=status.HTTP_201_CREATED)


