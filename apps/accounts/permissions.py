from rest_framework import permissions


class IsSuperAdmin(permissions.BasePermission):
    """Allow access only to super admins."""

    message = "Only super admins can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_super_admin
        )


class IsOrgAdmin(permissions.BasePermission):
    """Allow access only to organization admins."""

    message = "Only organization admins can perform this action."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_super_admin:
            return True
        if not (request.user.is_admin and request.user.organization):
            return False
        # Check organization is active
        if not request.user.organization.is_active:
            return False
        return True


class IsOrgMember(permissions.BasePermission):
    """Allow access only to members of an active organization."""

    message = "You must be a member of an active organization."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.user.is_super_admin:
            return True
        if not request.user.organization:
            return False
        # Check organization is active
        if not request.user.organization.is_active:
            return False
        return True


class IsSameOrganization(permissions.BasePermission):
    """Ensure user belongs to the same organization as the resource."""

    message = "Cross-organization access is not allowed."

    def has_object_permission(self, request, view, obj):
        if request.user.is_super_admin:
            return True
        if hasattr(obj, "organization"):
            return obj.organization == request.user.organization
        if hasattr(obj, "org"):
            return obj.org == request.user.organization
        return False
