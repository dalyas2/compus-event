from django.conf import settings

from events.services.notification_service import unread_count


def site_context(request):
    """Expose the unread notification count and optional feature switches."""
    user = getattr(request, "user", None)
    is_authenticated = user is not None and user.is_authenticated
    return {
        "unread_notifications": unread_count(user) if is_authenticated else 0,
        "password_reset_enabled": settings.PASSWORD_RESET_ENABLED,
    }
