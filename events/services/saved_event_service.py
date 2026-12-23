from accounts.models import User
from events.models import Event, SavedEvent
from events.services.exceptions import EventNotFoundError, PermissionDeniedError


def toggle_saved_event(user, event_id):
    """Save or unsave an event for a student; return whether it is now saved."""
    if getattr(user, "role", None) != User.Role.STUDENT:
        raise PermissionDeniedError("فقط دانشجویان می‌توانند رویدادها را ذخیره کنند.")
    if not Event.objects.filter(pk=event_id).exists():
        raise EventNotFoundError("رویداد پیدا نشد.")
    saved, created = SavedEvent.objects.get_or_create(user=user, event_id=event_id)
    if not created:
        saved.delete()
    return created
