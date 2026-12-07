from django.db import transaction
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration
from events.services.exceptions import (
    CapacityBelowConfirmedError,
    EventCancelledError,
    EventNotFoundError,
    InvalidEventDataError,
    PermissionDeniedError,
)
from events.services.registration_service import promote_from_waitlist


_EDITABLE_EVENT_FIELDS = {
    "title",
    "description",
    "category",
    "start_time",
    "end_time",
    "location",
    "capacity",
}


def _require_organizer(organizer):
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("Only organizers may manage events.")


def _require_event_owner(organizer, event):
    if event.organizer_id != organizer.pk:
        raise PermissionDeniedError("You may only manage your own events.")


def create_event(organizer, **data):
    """Enforce organizer-only creation and the requested event-data validation."""
    _require_organizer(organizer)
    invalid_fields = set(data) - _EDITABLE_EVENT_FIELDS
    if invalid_fields:
        raise InvalidEventDataError("Only event details may be provided.")

    start_time = data.get("start_time")
    end_time = data.get("end_time")
    capacity = data.get("capacity")
    if start_time is None or end_time is None or capacity is None:
        raise InvalidEventDataError("Start time, end time, and capacity are required.")
    if not isinstance(capacity, int) or isinstance(capacity, bool):
        raise InvalidEventDataError("Capacity must be a positive integer.")

    try:
        valid = (
            end_time > start_time
            and capacity >= 1
            and start_time > timezone.now()
        )
    except TypeError as error:
        raise InvalidEventDataError("Event dates and capacity are invalid.") from error

    if not valid:
        raise InvalidEventDataError(
            "End time must follow start time, capacity must be positive, "
            "and the event must start in the future."
        )

    return Event.objects.create(organizer=organizer, **data)


def update_event(organizer, event_id, **data):
    """Enforce owner access, cancellation protection, R3 promotion, and R6."""
    _require_organizer(organizer)

    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("Event not found.") from error
        _require_event_owner(organizer, event)
        if event.is_cancelled:
            raise EventCancelledError("Cancelled events cannot be edited.")
        invalid_fields = set(data) - _EDITABLE_EVENT_FIELDS
        if invalid_fields:
            raise InvalidEventDataError(
                "Only event details and capacity may be updated."
            )

        start_time = data.get("start_time", event.start_time)
        end_time = data.get("end_time", event.end_time)
        try:
            valid_times = end_time > start_time
        except TypeError as error:
            raise InvalidEventDataError(
                "Event dates are invalid."
            ) from error
        if not valid_times:
            raise InvalidEventDataError("End time must follow start time.")

        old_capacity = event.capacity
        new_capacity = data.get("capacity", old_capacity)
        if not isinstance(new_capacity, int) or isinstance(new_capacity, bool):
            raise InvalidEventDataError("Capacity must be a positive integer.")
        confirmed_count = Registration.objects.filter(
            event=event,
            status=Registration.Status.CONFIRMED,
        ).count()
        if new_capacity < confirmed_count:
            raise CapacityBelowConfirmedError(
                "Capacity cannot be lower than the number of confirmed registrations."
            )
        if new_capacity < 1:
            raise InvalidEventDataError("Capacity must be at least one.")

        for field, value in data.items():
            setattr(event, field, value)
        event.save()

        if new_capacity > old_capacity:
            promote_from_waitlist(event)
        return event


def cancel_event(organizer, event_id):
    """Enforce organizer ownership and R7 while cancelling an event."""
    _require_organizer(organizer)

    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("Event not found.") from error
        _require_event_owner(organizer, event)
        if event.is_cancelled:
            raise EventCancelledError("This event is already cancelled.")

        event.is_cancelled = True
        event.save(update_fields=("is_cancelled",))
        return event
