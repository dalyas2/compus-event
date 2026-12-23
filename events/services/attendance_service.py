from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from accounts.models import User
from events.models import Feedback, Registration
from events.services.exceptions import (
    CheckInError,
    FeedbackNotAllowedError,
    InvalidEventDataError,
    PermissionDeniedError,
)

CHECK_IN_OPENS_BEFORE = timedelta(hours=2)


def check_in_is_open(event):
    """Report whether R9 currently allows recording attendance."""
    return (
        not event.is_cancelled
        and event.start_time - CHECK_IN_OPENS_BEFORE <= timezone.now()
    )


def get_ticket_for_organizer(organizer, ticket_code):
    """Load a ticket, allowing only the organizer who owns its event."""
    registration = (
        Registration.objects.select_related("user", "event")
        .filter(ticket_code=ticket_code)
        .first()
    )
    if registration is None:
        raise CheckInError("بلیتی با این کد پیدا نشد.")
    if (
        getattr(organizer, "role", None) != User.Role.ORGANIZER
        or registration.event.organizer_id != organizer.pk
    ):
        raise PermissionDeniedError("این بلیت برای رویداد شما نیست.")
    return registration


def set_attendance(organizer, ticket_code, present=True):
    """Enforce R9 while recording or undoing attendance."""
    with transaction.atomic():
        registration = get_ticket_for_organizer(organizer, ticket_code)
        registration = (
            Registration.objects.select_for_update(of=("self",))
            .select_related("user", "event")
            .get(pk=registration.pk)
        )
        if registration.status != Registration.Status.CONFIRMED:
            raise CheckInError("این فرد در لیست انتظار است و بلیت قطعی ندارد.")
        if registration.event.is_cancelled:
            raise CheckInError("این رویداد لغو شده است.")
        if not check_in_is_open(registration.event):
            raise CheckInError("ثبت حضور از دو ساعت پیش از شروع رویداد باز می‌شود.")
        if present and registration.checked_in_at:
            raise CheckInError("حضور این فرد پیش‌تر ثبت شده است.")
        registration.checked_in_at = timezone.now() if present else None
        registration.save(update_fields=("checked_in_at",))
        return registration


def can_leave_feedback(registration):
    """Enforce R10: only confirmed registrants, only after a held event has ended."""
    return (
        registration is not None
        and registration.status == Registration.Status.CONFIRMED
        and not registration.event.is_cancelled
        and registration.event.end_time <= timezone.now()
    )


def save_feedback(user, event_id, rating, comment=""):
    """Enforce R10 and keep one editable feedback per registration."""
    registration = (
        Registration.objects.select_related("event")
        .filter(user=user, event_id=event_id)
        .first()
    )
    if not can_leave_feedback(registration):
        raise FeedbackNotAllowedError(
            "بازخورد فقط پس از پایان رویداد و برای شرکت‌کنندگان قطعی ممکن است."
        )
    if rating not in range(1, 6):
        raise InvalidEventDataError("امتیاز باید بین ۱ تا ۵ باشد.")
    feedback, _created = Feedback.objects.update_or_create(
        registration=registration,
        defaults={"rating": rating, "comment": comment.strip()},
    )
    return feedback
