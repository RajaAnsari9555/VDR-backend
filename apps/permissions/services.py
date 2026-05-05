from django.core.cache import cache

from .models import FilePermission, FolderPermission


def get_user_permissions_for_folder(user, folder):
    """
    Get effective permissions for a user on a folder.
    Checks direct permissions and inherited from parent folders.
    Returns dict of permission flags.
    """
    if user.is_super_admin or user.is_admin:
        return {
            "can_view": True, "can_upload": True,
            "can_download": True, "can_edit": True, "can_delete": True,
        }

    cache_key = f"perm:user:{user.id}:folder:{folder.id}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    permissions = {
        "can_view": False, "can_upload": False,
        "can_download": False, "can_edit": False, "can_delete": False,
    }

    from .models import UserFolderPermission

    # Check direct group folder permissions
    folder_perms = FolderPermission.objects.filter(
        folder=folder, permission_group__members=user,
    ).select_related("permission_group")

    for fp in folder_perms:
        pg = fp.permission_group
        permissions["can_view"] = permissions["can_view"] or pg.can_view
        permissions["can_upload"] = permissions["can_upload"] or pg.can_upload
        permissions["can_download"] = permissions["can_download"] or pg.can_download
        permissions["can_edit"] = permissions["can_edit"] or pg.can_edit
        permissions["can_delete"] = permissions["can_delete"] or pg.can_delete

    # Check direct user folder permissions
    user_folder_perms = UserFolderPermission.objects.filter(
        folder=folder, user=user
    )
    
    for up in user_folder_perms:
        permissions["can_view"] = permissions["can_view"] or up.can_view
        permissions["can_upload"] = permissions["can_upload"] or up.can_upload
        permissions["can_download"] = permissions["can_download"] or up.can_download
        permissions["can_edit"] = permissions["can_edit"] or (up.can_delete or up.can_view)  # Map granular to edit if needed, or just let them be separate
        permissions["can_delete"] = permissions["can_delete"] or up.can_delete

    # Check inherited permissions from parent folders
    if not any(permissions.values()) and folder.parent:
        parent = folder.parent
        seen = set()
        while parent and parent.pk not in seen:
            seen.add(parent.pk)
            parent_group_perms = FolderPermission.objects.filter(
                folder=parent, permission_group__members=user, inherit=True,
            ).select_related("permission_group")
            for fp in parent_group_perms:
                pg = fp.permission_group
                permissions["can_view"] = permissions["can_view"] or pg.can_view
                permissions["can_upload"] = permissions["can_upload"] or pg.can_upload
                permissions["can_download"] = permissions["can_download"] or pg.can_download
                permissions["can_edit"] = permissions["can_edit"] or pg.can_edit
                permissions["can_delete"] = permissions["can_delete"] or pg.can_delete
                
            parent_user_perms = UserFolderPermission.objects.filter(
                folder=parent, user=user, inherit=True
            )
            for up in parent_user_perms:
                permissions["can_view"] = permissions["can_view"] or up.can_view
                permissions["can_upload"] = permissions["can_upload"] or up.can_upload
                permissions["can_download"] = permissions["can_download"] or up.can_download
                permissions["can_edit"] = permissions["can_edit"] or (up.can_delete or up.can_view)
                permissions["can_delete"] = permissions["can_delete"] or up.can_delete

            if any(permissions.values()):
                break
            parent = parent.parent

    cache.set(cache_key, permissions, timeout=300)
    return permissions


def get_user_permissions_for_file(user, file_obj):
    """Get effective permissions for a user on a file."""
    if user.is_super_admin or user.is_admin:
        return {
            "can_view": True, "can_upload": True,
            "can_download": True, "can_edit": True, "can_delete": True,
        }

    cache_key = f"perm:user:{user.id}:file:{file_obj.id}"
    cached = cache.get(cache_key)
    if cached:
        return cached

    # Check file-level permissions first
    file_perms = FilePermission.objects.filter(
        file=file_obj, permission_group__members=user,
    ).select_related("permission_group")

    if file_perms.exists():
        permissions = {
            "can_view": False, "can_upload": False,
            "can_download": False, "can_edit": False, "can_delete": False,
        }
        for fp in file_perms:
            pg = fp.permission_group
            permissions["can_view"] = permissions["can_view"] or pg.can_view
            permissions["can_upload"] = permissions["can_upload"] or pg.can_upload
            permissions["can_download"] = permissions["can_download"] or pg.can_download
            permissions["can_edit"] = permissions["can_edit"] or pg.can_edit
            permissions["can_delete"] = permissions["can_delete"] or pg.can_delete
        cache.set(cache_key, permissions, timeout=300)
        return permissions

    # Fall back to folder permissions
    permissions = get_user_permissions_for_folder(user, file_obj.folder)
    cache.set(cache_key, permissions, timeout=300)
    return permissions


def invalidate_permission_cache(user_id=None, folder_id=None, file_id=None):
    """
    Invalidate permission caches when permissions change.
    Fix #10: Supports invalidating all caches for a user using key prefix deletion.
    """
    if user_id and folder_id:
        cache.delete(f"perm:user:{user_id}:folder:{folder_id}")
    if user_id and file_id:
        cache.delete(f"perm:user:{user_id}:file:{file_id}")

    # When only user_id is given (e.g., group membership changed),
    # delete ALL permission caches for that user
    if user_id and not folder_id and not file_id:
        _invalidate_all_user_perms(user_id)


def _invalidate_all_user_perms(user_id):
    """
    Invalidate all permission cache entries for a user.
    Uses Redis SCAN to find and delete matching keys.
    Falls back to deleting known keys if SCAN is not available.
    """
    try:
        # Try Redis-native key pattern deletion
        from django_redis import get_redis_connection
        conn = get_redis_connection("default")
        pattern = f"*perm:user:{user_id}:*"
        cursor = 0
        while True:
            cursor, keys = conn.scan(cursor, match=pattern, count=100)
            if keys:
                conn.delete(*keys)
            if cursor == 0:
                break
    except (ImportError, Exception):
        # Fallback: invalidate by querying the user's permission assignments
        try:
            from django.contrib.auth import get_user_model
            from .models import UserFolderPermission
            User = get_user_model()
            user = User.objects.get(pk=user_id)

            # Get all folders the user has group permissions on
            folder_ids = list(FolderPermission.objects.filter(
                permission_group__members=user,
            ).values_list("folder_id", flat=True).distinct())
            
            # Get all folders the user has direct permissions on
            direct_folder_ids = list(UserFolderPermission.objects.filter(
                user=user,
            ).values_list("folder_id", flat=True).distinct())
            
            all_folder_ids = set(folder_ids + direct_folder_ids)

            for fid in all_folder_ids:
                cache.delete(f"perm:user:{user_id}:folder:{fid}")

            # Get all files the user has permissions on
            file_ids = FilePermission.objects.filter(
                permission_group__members=user,
            ).values_list("file_id", flat=True).distinct()

            for fid in file_ids:
                cache.delete(f"perm:user:{user_id}:file:{fid}")

        except Exception:
            pass
