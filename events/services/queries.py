from collections import Counter
from datetime import timedelta

from django.db.models import (
    Avg,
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
from events import jalali
from events.models import Event, Feedback, Registration, SavedEvent
from events.services.attendance_service import can_leave_feedback
from events.services.exceptions import EventNotFoundError, PermissionDeniedError
from events.services.registration_service import (
    RegistrationState,
    get_state_for_registration,
    registration_closed_reason,
)


def _capacity_percentage_expression():
    return ExpressionWrapper(
        Value(100.0) * F("confirmed_count") / F("capacity"),
        output_field=FloatField(),
    )


CATEGORY_STYLES = {
    Event.Category.WORKSHOP: ("category-workshop", "bi-tools"),
    Event.Category.SEMINAR: ("category-seminar", "bi-mic-fill"),
    Event.Category.COMPETITION: ("category-competition", "bi-trophy-fill"),
    Event.Category.SCIENTIFIC_VISIT: ("category-visit", "bi-bus-front-fill"),
    Event.Category.OTHER: ("category-other", "bi-calendar2-event-fill"),
}


def _category_display_annotations():
    def annotation(index):
        return Case(
            *(
                When(category=category, then=Value(style[index]))
                for category, style in CATEGORY_STYLES.items()
            ),
            default=Value(CATEGORY_STYLES[Event.Category.OTHER][index]),
            output_field=CharField(),
        )

    return {"category_css_class": annotation(0), "category_icon": annotation(1)}


def _with_display_data(events):
    """Annotate R1 confirmed counts, remaining capacity, and display helpers."""
    now = timezone.now()
    return events.annotate(
        confirmed_count=Count(
            "registrations",
            filter=Q(registrations__status=Registration.Status.CONFIRMED),
        ),
    ).annotate(
        remaining_capacity=F("capacity") - F("confirmed_count"),
    ).annotate(
        is_full=Case(
            When(remaining_capacity__lte=0, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        registration_over=Case(
            When(
                Q(start_time__lte=now) | Q(registration_deadline__lte=now),
                then=Value(True),
            ),
            default=Value(False),
            output_field=BooleanField(),
        ),
        capacity_percentage=_capacity_percentage_expression(),
        **_category_display_annotations(),
    )


PERIOD_CHOICES = (
    ("today", "امروز"),
    ("week", "هفت روز آینده"),
    ("month", "سی روز آینده"),
    ("past", "برگزارشده"),
)
SORT_CHOICES = (
    ("start", "نزدیک‌ترین زمان"),
    ("newest", "تازه‌ترین"),
    ("popular", "پرطرفدارترین"),
)


def list_events(search=None, category=None, period=None, available=False, sort=None):
    """Enforce R7 visibility while filtering and sorting the public event list."""
    now = timezone.now()
    events = Event.objects.filter(is_cancelled=False)
    if period == "past":
        events = events.filter(start_time__lte=now)
    else:
        events = events.filter(start_time__gt=now)
    if period == "today":
        tomorrow = timezone.localtime(now).replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(days=1)
        events = events.filter(start_time__lt=tomorrow)
    elif period == "week":
        events = events.filter(start_time__lt=now + timedelta(days=7))
    elif period == "month":
        events = events.filter(start_time__lt=now + timedelta(days=30))
    events = _with_display_data(events)
    if search:
        events = events.filter(
            Q(title__icontains=search)
            | Q(description__icontains=search)
            | Q(location__icontains=search)
        )
    if category:
        events = events.filter(category=category)
    if available:
        events = events.filter(is_full=False, registration_over=False)
    if sort == "newest":
        return events.order_by("-created_at", "-pk")
    if sort == "popular":
        return events.order_by("-confirmed_count", "start_time", "pk")
    if period == "past":
        return events.order_by("-start_time", "-pk")
    return events.order_by("start_time", "pk")


def list_upcoming_events(search=None, category=None):
    """Enforce R7 visibility and report R1 confirmed counts and remaining capacity."""
    return list_events(search=search, category=category)


def get_home_data(user):
    """Prepare the next public events and per-category counts for the homepage."""
    counts = Counter(
        Event.objects.filter(
            is_cancelled=False,
            start_time__gt=timezone.now(),
        ).values_list("category", flat=True)
    )
    events = with_user_state(list_events()[:7], user)
    upcoming = list(events)
    # Fill whole rows of three once there is more than one row.
    if len(upcoming) > 3:
        upcoming = upcoming[:len(upcoming) // 3 * 3]
    return {
        "agenda_events": events[:5],
        "upcoming_events": upcoming,
        "category_counts": [
            {
                "value": value,
                "label": label,
                "count": counts[value],
                "css_class": CATEGORY_STYLES[value][0],
                "icon": CATEGORY_STYLES[value][1],
            }
            for value, label in Event.Category.choices
        ],
    }


def get_month_calendar(year, month):
    """Arrange a Jalali month's public events (R7) into Saturday-first weeks."""
    first = jalali.jdatetime.date(year, month, 1)
    following = jalali.jdatetime.date(*jalali.next_month(year, month), 1)
    by_day = {}
    events = Event.objects.filter(
        is_cancelled=False,
        start_time__gte=jalali.day_start(first),
        start_time__lt=jalali.day_start(following),
    ).annotate(**_category_display_annotations()).order_by("start_time", "pk")
    for event in events:
        by_day.setdefault(jalali.to_jalali(event.start_time).day, []).append(event)

    today = jalali.to_jalali(timezone.now())
    cells = [None] * first.weekday()
    for number in range(1, (following.togregorian() - first.togregorian()).days + 1):
        day = jalali.jdatetime.date(year, month, number)
        cells.append(
            {
                "number": number,
                "weekday": jalali.weekday_name(day),
                "is_today": day == today,
                "events": by_day.get(number, []),
            }
        )
    cells += [None] * (-len(cells) % 7)
    return [cells[index:index + 7] for index in range(0, len(cells), 7)]


def get_event_categories():
    """Provide the configured event categories for the event-list filter."""
    return Event.Category.choices


def get_event_detail_data(user, event_id):
    """Prepare event and registration-state display data, including R7 cancellations."""
    try:
        event = (
            _with_display_data(Event.objects.all())
            .select_related("organizer")
            .get(pk=event_id)
        )
    except Event.DoesNotExist as error:
        raise EventNotFoundError("رویداد پیدا نشد.") from error

    role = getattr(user, "role", None)
    is_student = role == User.Role.STUDENT
    registration = None
    if is_student:
        registration = (
            Registration.objects.select_related("event", "feedback")
            .filter(user=user, event=event)
            .first()
        )
    if registration is not None:
        registration_state = get_state_for_registration(registration, event)
    elif is_student and event.is_cancelled:
        registration_state = RegistrationState(state="EVENT_CANCELLED")
    else:
        registration_state = RegistrationState(state="NOT_REGISTERED")

    can_manage_event = role == User.Role.ORGANIZER and event.organizer_id == user.pk
    closed_reason = registration_closed_reason(event)
    has_started = event.start_time <= timezone.now()
    action = registration_state.action if is_student else None
    if (action == "register" and closed_reason) or (action == "cancel" and has_started):
        action = None
    is_confirmed = registration_state.state == "CONFIRMED"
    ratings = Feedback.objects.filter(registration__event=event)
    summary = ratings.aggregate(average=Avg("rating"), count=Count("id"))
    return {
        "event": event,
        "registration": registration,
        "registration_state": registration_state,
        "registration_action": action,
        "show_registration_status": is_student,
        "closed_reason": closed_reason,
        "can_manage_event": can_manage_event,
        "can_edit_event": can_manage_event and not event.is_cancelled,
        "has_ticket": is_confirmed and event.end_time > timezone.now(),
        "show_online_url": bool(event.online_url)
        and (is_confirmed or can_manage_event or role == User.Role.ADMIN),
        "can_save_event": is_student and not event.is_cancelled,
        "is_saved": is_student
        and SavedEvent.objects.filter(user=user, event=event).exists(),
        "can_leave_feedback": can_leave_feedback(registration),
        "own_feedback": getattr(registration, "feedback", None),
        "rating_average": summary["average"],
        "rating_count": summary["count"],
        "comments": ratings.exclude(comment="")[:10],
    }


def get_student_registrations(user):
    """Enforce student access and preserve R7 registrations for cancelled events."""
    if getattr(user, "role", None) != User.Role.STUDENT:
        raise PermissionDeniedError("فقط دانشجویان می‌توانند ثبت‌نام‌های خود را ببینند.")
    return Registration.objects.filter(user=user).select_related("event", "feedback")


def get_student_agenda(user):
    """Split a student's registrations into upcoming and finished or cancelled ones."""
    now = timezone.now()
    upcoming, archive = [], []
    for registration in get_student_registrations(user).order_by("event__start_time"):
        event = registration.event
        event.category_css_class, event.category_icon = CATEGORY_STYLES[event.category]
        item = {
            "registration": registration,
            "state": get_state_for_registration(registration, event),
            "needs_feedback": can_leave_feedback(registration)
            and getattr(registration, "feedback", None) is None,
        }
        is_active = not event.is_cancelled and event.end_time > now
        (upcoming if is_active else archive).append(item)
    archive.reverse()
    return upcoming, archive


def with_user_state(events, user):
    """Attach the student's own registration and saved state to listed events."""
    events = list(events)
    if getattr(user, "role", None) != User.Role.STUDENT:
        return events
    event_ids = [event.pk for event in events]
    statuses = dict(
        Registration.objects.filter(user=user, event_id__in=event_ids).values_list(
            "event_id",
            "status",
        )
    )
    saved_ids = set(
        SavedEvent.objects.filter(user=user, event_id__in=event_ids).values_list(
            "event_id",
            flat=True,
        )
    )
    for event in events:
        event.own_status = statuses.get(event.pk, "")
        event.is_saved = event.pk in saved_ids
    return events


def list_similar_events(event):
    """Suggest upcoming public events of the same category."""
    return list_events(category=event.category).exclude(pk=event.pk)[:3]


def list_saved_events(user):
    """List a student's saved events that are still publicly visible under R7."""
    return _with_display_data(
        Event.objects.filter(
            pk__in=SavedEvent.objects.filter(user=user).values("event_id"),
            is_cancelled=False,
        )
    ).order_by("start_time", "pk")


def get_ticket(user, event_id):
    """Return the student's own confirmed ticket for an active event."""
    registration = (
        Registration.objects.select_related("event", "user")
        .filter(
            user=user,
            event_id=event_id,
            status=Registration.Status.CONFIRMED,
            event__is_cancelled=False,
        )
        .first()
    )
    if registration is None:
        raise EventNotFoundError("بلیتی برای این رویداد ندارید.")
    return registration


def get_organizer_summary(organizer):
    """Summarize an organizer's events, R1 confirmations, and R9 attendance."""
    now = timezone.now()
    events = Event.objects.filter(organizer=organizer, is_cancelled=False)
    confirmed = Registration.objects.filter(
        event__in=events,
        status=Registration.Status.CONFIRMED,
    )
    held = confirmed.filter(event__end_time__lte=now)
    held_count = held.count()
    attended = held.filter(checked_in_at__isnull=False).count()
    return {
        "upcoming_count": events.filter(start_time__gt=now).count(),
        "confirmed_total": confirmed.count(),
        "attendance_rate": round(100 * attended / held_count) if held_count else None,
        "rating_average": Feedback.objects.filter(
            registration__event__in=events,
        ).aggregate(value=Avg("rating"))["value"],
    }


def get_admin_overview():
    """Report confirmed registrations by category and the busiest upcoming events."""
    counts = Counter(
        Registration.objects.filter(
            status=Registration.Status.CONFIRMED,
        ).values_list("event__category", flat=True)
    )
    highest = max(counts.values(), default=0)
    return {
        "category_stats": [
            {
                "label": label,
                "count": counts[value],
                "percentage": round(100 * counts[value] / highest) if highest else 0,
            }
            for value, label in Event.Category.choices
        ],
        "busiest_events": list_events(sort="popular")[:5],
        "confirmed_total": sum(counts.values()),
    }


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
        attended_count=Count(
            "registrations",
            filter=Q(registrations__checked_in_at__isnull=False),
        ),
        capacity_percentage=_capacity_percentage_expression(),
        is_finished=Case(
            When(end_time__lte=timezone.now(), then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        **_category_display_annotations(),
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
