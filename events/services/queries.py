from django.db.models import (
    BooleanField,
    Case,
    CharField,
    Count,
    ExpressionWrapper,
    F,
    FloatField,
    Q,
    Value,
    When,
)
from django.db.models.functions import Concat
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration
from events.services.exceptions import EventNotFoundError, PermissionDeniedError
from events.services.registration_service import (
    RegistrationState,
    get_registration_state,
)


def _capacity_percentage_expression():
    return ExpressionWrapper(
        Value(100.0) * F("confirmed_count") / F("capacity"),
        output_field=FloatField(),
    )


def _category_display_annotations():
    return {
        "category_css_class": Case(
            When(category=Event.Category.WORKSHOP, then=Value("category-workshop")),
            When(category=Event.Category.SEMINAR, then=Value("category-seminar")),
            When(
                category=Event.Category.COMPETITION,
                then=Value("category-competition"),
            ),
            When(
                category=Event.Category.SCIENTIFIC_VISIT,
                then=Value("category-visit"),
            ),
            default=Value("category-other"),
            output_field=CharField(),
        ),
        "category_icon": Case(
            When(category=Event.Category.WORKSHOP, then=Value("bi-tools")),
            When(category=Event.Category.SEMINAR, then=Value("bi-mic-fill")),
            When(category=Event.Category.COMPETITION, then=Value("bi-trophy-fill")),
            When(
                category=Event.Category.SCIENTIFIC_VISIT,
                then=Value("bi-bus-front-fill"),
            ),
            default=Value("bi-calendar2-event-fill"),
            output_field=CharField(),
        ),
    }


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
        capacity_percentage=_capacity_percentage_expression(),
        **_category_display_annotations(),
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
        ).annotate(
            capacity_percentage=_capacity_percentage_expression(),
            **_category_display_annotations(),
        ).select_related("organizer").get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("رویداد پیدا نشد.") from error

    is_student = getattr(user, "role", None) == User.Role.STUDENT
    registration_state = (
        get_registration_state(user, event)
        if is_student
        else RegistrationState(state="NOT_REGISTERED")
    )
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
        raise PermissionDeniedError("فقط دانشجویان می‌توانند ثبت‌نام‌های خود را ببینند.")
    return Registration.objects.filter(user=user).select_related("event")


def get_organizer_events(organizer):
    """Enforce organizer access and annotate R1 confirmed and R2 waitlist counts."""
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("فقط برگزارکنندگان می‌توانند رویدادهای خود را ببینند.")
    return Event.objects.filter(organizer=organizer).annotate(
        confirmed_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.CONFIRMED),
        ),
        waitlist_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.WAITLISTED),
        ),
    ).annotate(
        capacity_percentage=_capacity_percentage_expression(),
    ).order_by("-start_time")


def get_organizer_event(organizer, event_id):
    """Enforce organizer ownership when retrieving an event for editing."""
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("فقط برگزارکنندگان می‌توانند رویدادها را مدیریت کنند.")

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("رویداد پیدا نشد.") from error
    if event.organizer_id != organizer.pk:
        raise PermissionDeniedError("شما فقط می‌توانید رویدادهای خود را مدیریت کنید.")
    return event


def get_attendees(organizer, event_id):
    """Enforce organizer ownership and return R2 waitlist order."""
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("فقط برگزارکنندگان می‌توانند شرکت‌کنندگان رویداد را ببینند.")

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("رویداد پیدا نشد.") from error
    if event.organizer_id != organizer.pk:
        raise PermissionDeniedError(
            "شما فقط می‌توانید شرکت‌کنندگان رویدادهای خود را ببینید."
        )

    registrations = Registration.objects.filter(event=event).select_related("user")
    confirmed = registrations.filter(
        status=Registration.Status.CONFIRMED,
    ).order_by("created_at", "id")
    waitlisted = registrations.filter(
        status=Registration.Status.WAITLISTED,
    ).order_by("created_at", "id")
    confirmed_attendees = list(confirmed)
    waitlisted_attendees = list(waitlisted)
    return (
        event,
        confirmed_attendees,
        waitlisted_attendees,
        len(confirmed_attendees),
        len(waitlisted_attendees),
    )


def get_admin_events(admin_user, search=None, category=None, status=None):
    """Return all events for authorized admin dashboard filtering."""
    if getattr(admin_user, "role", None) != User.Role.ADMIN:
        raise PermissionDeniedError("فقط مدیر سامانه می‌تواند رویدادها را مدیریت کند.")

    events = Event.objects.select_related("organizer").annotate(
        confirmed_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.CONFIRMED),
        ),
        waitlist_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.WAITLISTED),
        ),
        organizer_full_name=Concat(
            "organizer__first_name",
            Value(" "),
            "organizer__last_name",
        ),
    )
    if search:
        events = events.filter(
            Q(title__icontains=search)
            | Q(organizer__username__icontains=search)
            | Q(organizer_full_name__icontains=search)
        )
    if category in Event.Category.values:
        events = events.filter(category=category)
    if status == "published":
        events = events.filter(is_cancelled=False)
    elif status == "cancelled":
        events = events.filter(is_cancelled=True)
    return events.order_by("-start_time", "-pk")


def get_admin_event(admin_user, event_id):
    """Return event detail for an authorized admin dashboard."""
    if getattr(admin_user, "role", None) != User.Role.ADMIN:
        raise PermissionDeniedError("فقط مدیر سامانه می‌تواند رویدادها را مدیریت کند.")
    try:
        return Event.objects.select_related("organizer").get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("رویداد پیدا نشد.") from error
