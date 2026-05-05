import logging

from .models import AuditLog

logger = logging.getLogger(__name__)


def log_action(user, action, resource_type, resource_id="", ip_address=None, user_agent="", details=None):
    """Create an audit log entry."""
    try:
        AuditLog.objects.create(
            user=user,
            organization=user.organization if hasattr(user, "organization") and user.organization else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details=details or {},
        )
    except Exception as e:
        logger.error(f"Failed to create audit log: {e}")
