from dataclasses import dataclass

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration
from events.services.exceptions import (
    AlreadyRegisteredError,
    EventCancelledError,
    EventNotFoundError,
    EventStartedError,
    NotRegisteredError,
    PermissionDeniedError,
)


@dataclass(frozen=True)
class RegistrationState:
    state: str
    waitlist_position: int | None = None

    @property
    def display_label(self):
        labels = {
            "NOT_REGISTERED": "ثبت‌نام‌نشده",
            "CONFIRMED": "تأییدشده",
            "EVENT_CANCELLED": "رویداد لغوشده",
        }
        if self.state == "WAITLISTED":
            return f"لیست انتظار #{self.waitlist_position}"
        return labels[self.state]

    @property
    def action(self):
        actions = {
            "NOT_REGISTERED": "register",
            "CONFIRMED": "cancel",
            "WAITLISTED": "cancel",
        }
        return actions.get(self.state)

    @property
    def badge_class(self):
        classes = {
            "NOT_REGISTERED": "status-not-registered",
            "CONFIRMED": "status-confirmed",
            "WAITLISTED": "status-waitlisted",
            "EVENT_CANCELLED": "status-cancelled",
        }
        return classes[self.state]


def _confirmed_count(event):
    return Registration.objects.filter(
        event=event,
        status=Registration.Status.CONFIRMED,
    ).count()


def _require_student(user):
    if getattr(user, "role", None) != User.Role.STUDENT:
        raise PermissionDeniedError("فقط دانشجویان می‌توانند در رویدادها ثبت‌نام کنند.")


def register_for_event(user, event_id):
    """Enforce student access and R1, R2, R4, and R5 while registering."""
    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("رویداد پیدا نشد.") from error
        _require_student(user)

        if event.is_cancelled:
            raise EventCancelledError("ثبت‌نام در رویداد لغوشده امکان‌پذیر نیست.")
        if event.start_time <= timezone.now():
            raise EventStartedError("پس از شروع رویداد امکان ثبت‌نام وجود ندارد.")
        if Registration.objects.filter(event=event, user=user).exists():
            raise AlreadyRegisteredError(
                "شما پیش‌تر برای این رویداد ثبت‌نام کرده‌اید."
            )

        status = (
            Registration.Status.CONFIRMED
            if _confirmed_count(event) < event.capacity
            else Registration.Status.WAITLISTED
        )
        return Registration.objects.create(
            user=user,
            event=event,
            status=status,
        )


def promote_from_waitlist(event):
    """Enforce R3; call only inside a transaction holding the event row lock."""
    while _confirmed_count(event) < event.capacity:
        registration = (
            Registration.objects.select_for_update()
            .filter(event=event, status=Registration.Status.WAITLISTED)
            .order_by("created_at", "id")
            .first()
        )
        if registration is None:
            break
        registration.status = Registration.Status.CONFIRMED
        registration.save(update_fields=("status",))


def cancel_registration(user, event_id):
    """Enforce R3 and R5 when a student cancels a registration."""
    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("رویداد پیدا نشد.") from error
        _require_student(user)

        if event.is_cancelled:
            raise EventCancelledError(
                "ثبت‌نام رویداد لغوشده قابل تغییر نیست."
            )
        if event.start_time <= timezone.now():
            raise EventStartedError(
                "پس از شروع رویداد امکان لغو ثبت‌نام وجود ندارد."
            )

        try:
            registration = Registration.objects.select_for_update().get(
                event=event,
                user=user,
            )
        except Registration.DoesNotExist as error:
            raise NotRegisteredError(
                "شما در این رویداد ثبت‌نام نکرده‌اید."
            ) from error

        was_confirmed = registration.status == Registration.Status.CONFIRMED
        registration.delete()
        if was_confirmed:
            promote_from_waitlist(event)


def get_registration_state(user, event):
    """Report R2 ordering and R7 cancellation state for an authenticated user's event."""
    if event.is_cancelled:
        return RegistrationState(state="EVENT_CANCELLED")

    registration = Registration.objects.filter(user=user, event=event).first()
    if registration is None:
        return RegistrationState(state="NOT_REGISTERED")
    if registration.status == Registration.Status.CONFIRMED:
        return RegistrationState(state="CONFIRMED")

    position = Registration.objects.filter(
        event=event,
        status=Registration.Status.WAITLISTED,
    ).filter(
        Q(created_at__lt=registration.created_at)
        | Q(created_at=registration.created_at, id__lte=registration.id)
    ).count()
    return RegistrationState(state="WAITLISTED", waitlist_position=position)
