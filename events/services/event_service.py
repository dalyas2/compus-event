from django.db import transaction
from django.utils import timezone

from accounts.models import User
from events.jalali import format_jalali
from events.models import Event, Notification, Registration
from events.services.exceptions import (
    CapacityBelowConfirmedError,
    EventCancelledError,
    EventHasRegistrationsError,
    EventNotFoundError,
    InvalidEventDataError,
    PermissionDeniedError,
)
from events.services.notification_service import notify
from events.services.registration_service import promote_from_waitlist


_EDITABLE_EVENT_FIELDS = {
    "title",
    "description",
    "category",
    "start_time",
    "end_time",
    "location",
    "capacity",
    "registration_deadline",
    "online_url",
}


def _require_organizer(organizer):
    if getattr(organizer, "role", None) != User.Role.ORGANIZER:
        raise PermissionDeniedError("فقط برگزارکنندگان می‌توانند رویدادها را مدیریت کنند.")


def _require_event_owner(organizer, event):
    if event.organizer_id != organizer.pk:
        raise PermissionDeniedError("شما فقط می‌توانید رویدادهای خود را مدیریت کنید.")


def _require_event_manager(user, event):
    if getattr(user, "role", None) == User.Role.ADMIN:
        return
    _require_organizer(user)
    _require_event_owner(user, event)


def _validate_deadline(deadline, start_time):
    """Enforce the R8 precondition that registration closes no later than the start."""
    if deadline is not None and deadline > start_time:
        raise InvalidEventDataError("مهلت ثبت‌نام باید پیش از شروع رویداد باشد.")


def _registered_users(event):
    return User.objects.filter(registrations__event=event, is_active=True)


def _notify_schedule_change(event, old_start, old_end, old_location):
    """Tell registrants when the time or place of an upcoming event changes."""
    changes = []
    if (event.start_time, event.end_time) != (old_start, old_end):
        changes.append(f"زمان جدید: {format_jalali(event.start_time)}")
    if event.location != old_location:
        changes.append(f"مکان جدید: {event.location}")
    if changes and not event.is_cancelled and event.end_time > timezone.now():
        notify(
            _registered_users(event),
            Notification.Kind.UPDATED,
            f"برنامه «{event.title}» تغییر کرد",
            "\n".join(changes),
            event=event,
        )


def create_event(organizer, **data):
    """Enforce organizer-only creation and the requested event-data validation."""
    _require_organizer(organizer)
    invalid_fields = set(data) - _EDITABLE_EVENT_FIELDS
    if invalid_fields:
        raise InvalidEventDataError("فقط اطلاعات رویداد را وارد کنید.")

    start_time = data.get("start_time")
    end_time = data.get("end_time")
    capacity = data.get("capacity")
    if start_time is None or end_time is None or capacity is None:
        raise InvalidEventDataError("زمان شروع، زمان پایان و ظرفیت الزامی هستند.")
    if not isinstance(capacity, int) or isinstance(capacity, bool):
        raise InvalidEventDataError("ظرفیت باید عددی صحیح و مثبت باشد.")

    try:
        valid = (
            end_time > start_time
            and capacity >= 1
            and start_time > timezone.now()
        )
    except TypeError as error:
        raise InvalidEventDataError("تاریخ‌های رویداد یا ظرفیت معتبر نیستند.") from error

    if not valid:
        raise InvalidEventDataError(
            "زمان پایان باید پس از زمان شروع باشد، ظرفیت باید مثبت باشد و "
            "رویداد باید در آینده آغاز شود."
        )

    _validate_deadline(data.get("registration_deadline"), start_time)
    return Event.objects.create(organizer=organizer, **data)


def update_event(organizer, event_id, *, notify_registrants=True, **data):
    """Enforce organizer/admin access, validation, R3 promotion, R6, and R8."""
    if getattr(organizer, "role", None) not in (
        User.Role.ORGANIZER,
        User.Role.ADMIN,
    ):
        raise PermissionDeniedError("فقط برگزارکنندگان یا مدیر سامانه می‌توانند رویدادها را ویرایش کنند.")

    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("رویداد پیدا نشد.") from error
        _require_event_manager(organizer, event)
        if event.is_cancelled and organizer.role != User.Role.ADMIN:
            raise EventCancelledError("رویداد لغوشده قابل ویرایش نیست.")
        invalid_fields = set(data) - _EDITABLE_EVENT_FIELDS
        if invalid_fields:
            raise InvalidEventDataError(
                "فقط اطلاعات رویداد و ظرفیت را می‌توان ویرایش کرد."
            )

        start_time = data.get("start_time", event.start_time)
        end_time = data.get("end_time", event.end_time)
        try:
            valid_times = end_time > start_time
        except TypeError as error:
            raise InvalidEventDataError(
                "تاریخ‌های رویداد معتبر نیستند."
            ) from error
        if not valid_times:
            raise InvalidEventDataError("زمان پایان باید پس از زمان شروع باشد.")

        _validate_deadline(
            data.get("registration_deadline", event.registration_deadline),
            start_time,
        )

        old_capacity = event.capacity
        old_schedule = (event.start_time, event.end_time, event.location)
        new_capacity = data.get("capacity", old_capacity)
        if not isinstance(new_capacity, int) or isinstance(new_capacity, bool):
            raise InvalidEventDataError("ظرفیت باید عددی صحیح و مثبت باشد.")
        confirmed_count = Registration.objects.filter(
            event=event,
            status=Registration.Status.CONFIRMED,
        ).count()
        if new_capacity < confirmed_count:
            raise CapacityBelowConfirmedError(
                "ظرفیت نمی‌تواند از تعداد ثبت‌نام‌های تأییدشده کمتر باشد."
            )
        if new_capacity < 1:
            raise InvalidEventDataError("ظرفیت باید دست‌کم یک نفر باشد.")

        for field, value in data.items():
            setattr(event, field, value)
        event.save()

        if notify_registrants:
            _notify_schedule_change(event, *old_schedule)
        if new_capacity > old_capacity and not event.is_cancelled:
            promote_from_waitlist(event)
        return event


def cancel_event(organizer, event_id):
    """Enforce organizer ownership or admin access and R7 while cancelling an event."""
    if getattr(organizer, "role", None) != User.Role.ADMIN:
        _require_organizer(organizer)

    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("رویداد پیدا نشد.") from error
        _require_event_manager(organizer, event)
        if event.is_cancelled:
            raise EventCancelledError("این رویداد قبلاً لغو شده است.")

        event.is_cancelled = True
        event.save(update_fields=("is_cancelled",))
        if event.end_time > timezone.now():
            notify(
                _registered_users(event),
                Notification.Kind.CANCELLED,
                f"رویداد «{event.title}» لغو شد",
                "این رویداد برگزار نخواهد شد.",
                event=event,
            )
        return event


def delete_event(admin_user, event_id):
    """Allow admins to delete only events without registrations."""
    if getattr(admin_user, "role", None) != User.Role.ADMIN:
        raise PermissionDeniedError("فقط مدیر سامانه می‌تواند رویدادها را حذف کند.")

    with transaction.atomic():
        try:
            event = Event.objects.select_for_update().get(pk=event_id)
        except Event.DoesNotExist as error:
            raise EventNotFoundError("رویداد پیدا نشد.") from error

        if Registration.objects.filter(event=event).exists():
            raise EventHasRegistrationsError(
                "این رویداد ثبت‌نام دارد و قابل حذف نیست؛ آن را لغو کنید."
            )

        title = event.title
        event.delete()
        return title


def announce_to_registrants(organizer, event_id, message):
    """Let the owning organizer send a message to everyone registered for an event."""
    _require_organizer(organizer)
    message = (message or "").strip()
    if not message:
        raise InvalidEventDataError("متن پیام را بنویسید.")

    try:
        event = Event.objects.get(pk=event_id)
    except Event.DoesNotExist as error:
        raise EventNotFoundError("رویداد پیدا نشد.") from error
    _require_event_owner(organizer, event)
    return notify(
        _registered_users(event),
        Notification.Kind.ANNOUNCEMENT,
        f"پیام برگزارکننده «{event.title}»",
        message,
        event=event,
    )
