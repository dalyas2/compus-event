from django.db.models import BooleanField, Case, Count, F, Q, Value, When
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration
from events.services.exceptions import EventNotFoundError, PermissionDeniedError
from events.services.registration_service import get_registration_state


def list_upcoming_events(search=None, category=None):
    """Enforce R7 visibility and report R1 confirmed counts and remaining capacity."""
    events = Event.objects.filter(
        is_cancelled=False,
        start_time__gt=timezone.now(),
    ).annotate(
        confirmed_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.CONFIRMED),
        ),
    ).annotate(
        remaining_capacity=F("capacity") - F("confirmed_count"),
    ).annotate(
        is_full=Case(
            When(remaining_capacity=0, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
    )
    if search:
        events = events.filter(title__icontains=search)
    if category:
        events = events.filter(category=category)
    return events.order_by("start_time")


def get_event_categories():
    """Provide the configured event categories for the event-list filter."""
    return Event.Category.choices


def get_event_detail_data(user, event_id):
    """Prepare event and registration-state display data, including R7 cancellations."""
    try:
        event = Event.objects.annotate(
            confirmed_count=Count(
                "registrations",
                filter=Q(registrations__status=Registration.Status.CONFIRMED),
            ),
        ).annotate(
            remaining_capacity=F("capacity") - F("confirmed_count"),
        ).select_related("organizer").get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("Event not found.") from error

    registration_state = get_registration_state(user, event)
    is_student = getattr(user, "role", None) == User.Role.STUDENT
    can_manage_event = (
        getattr(user, "role", None) == User.Role.ORGANIZER
        and event.organizer_id == user.pk
    )
    action = (
        registration_state.action
        if is_student
        else None
    )
    return {
        "event": event,
        "registration_state": registration_state,
        "registration_action": action,
        "show_registration_status": is_student,
        "can_manage_event": can_manage_event,
    }


def get_student_registrations(user):
    """Enforce student access and preserve R7 registrations for cancelled events."""
    if getattr(user, "role", None) != User.Role.STUDENT:
        raise PermissionDeniedError("Only students may view their registrations.")
    return Registration.objects.filter(user=user).select_related("event")


def get_organizer_events(organizer):
    """Enforce organizer access and annotate R1 confirmed and R2 waitlist counts."""
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("Only organizers may view organizer events.")
    return Event.objects.filter(organizer=organizer).annotate(
        confirmed_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.CONFIRMED),
        ),
        waitlist_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.WAITLISTED),
        ),
    ).order_by("-start_time")


def get_organizer_event(organizer, event_id):
    """Enforce organizer ownership when retrieving an event for editing."""
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("Only organizers may manage events.")

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("Event not found.") from error
    if event.organizer_id != organizer.pk:
        raise PermissionDeniedError("You may only manage your own events.")
    return event


def get_attendees(organizer, event_id):
    """Enforce organizer ownership and return R2 waitlist order."""
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("Only organizers may view event attendees.")

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("Event not found.") from error
    if event.organizer_id != organizer.pk:
        raise PermissionDeniedError("You may only view attendees for your own events.")

    registrations = Registration.objects.filter(event=event).select_related("user")
    confirmed = registrations.filter(
        status=Registration.Status.CONFIRMED,
    ).order_by("created_at", "id")
    waitlisted = registrations.filter(
        status=Registration.Status.WAITLISTED,
    ).order_by("created_at", "id")
    return event, list(confirmed), list(waitlisted)
