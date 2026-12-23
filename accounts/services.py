from django.db import transaction

from accounts.models import User
from events.models import Notification
from events.services.notification_service import notify


class AdminUserUpdateError(Exception):
    """Raised when an administrator user change violates safety rules."""


def set_user_role(user, role):
    """Set a valid role and synchronize Django admin staff access."""
    if role not in User.Role.values:
        raise ValueError("نقش کاربر معتبر نیست.")

    user.role = role
    user.is_staff = role == User.Role.ADMIN
    user.is_superuser = role == User.Role.ADMIN
    user.save()
    return user


def grant_organizer_role(users):
    """Grant the Organizer role to selected students and clear pending requests."""
    students = users.filter(role=User.Role.STUDENT)
    updated_count = 0
    for student in students.iterator():
        student.organizer_requested = False
        set_user_role(student, User.Role.ORGANIZER)
        updated_count += 1
    return updated_count


def request_organizer_role(user):
    """Record a student's request for the Organizer role."""
    if user.role != User.Role.STUDENT:
        raise AdminUserUpdateError("فقط دانشجویان می‌توانند این درخواست را ثبت کنند.")
    if user.organizer_requested:
        raise AdminUserUpdateError("درخواست شما پیش‌تر ثبت شده و در انتظار بررسی است.")
    user.organizer_requested = True
    user.save(update_fields=("organizer_requested",))


def pending_organizer_requests():
    return User.objects.filter(
        role=User.Role.STUDENT,
        organizer_requested=True,
        is_active=True,
    ).order_by("date_joined")


def _notify_organizer_granted(user):
    notify(
        [user],
        Notification.Kind.ACCOUNT,
        "نقش برگزارکننده برای شما فعال شد",
        "از این پس می‌توانید رویداد بسازید و ثبت‌نام‌ها را مدیریت کنید.",
    )


def decide_organizer_request(actor, user_id, approve):
    """Approve or reject a pending organizer request and tell the student."""
    if getattr(actor, "role", None) != User.Role.ADMIN:
        raise AdminUserUpdateError("فقط مدیر سامانه می‌تواند درخواست‌ها را بررسی کند.")
    with transaction.atomic():
        user = (
            User.objects.select_for_update()
            .filter(pk=user_id, role=User.Role.STUDENT, organizer_requested=True)
            .first()
        )
        if user is None:
            raise AdminUserUpdateError("این درخواست پیش‌تر بررسی شده است.")
        user.organizer_requested = False
        if approve:
            set_user_role(user, User.Role.ORGANIZER)
            _notify_organizer_granted(user)
        else:
            user.save(update_fields=("organizer_requested",))
            notify(
                [user],
                Notification.Kind.ACCOUNT,
                "درخواست برگزارکنندگی شما پذیرفته نشد",
                "می‌توانید از صفحه حساب کاربری دوباره درخواست بدهید.",
            )
        return user


def update_user_as_admin(actor, user_id, role, is_active):
    """Update an account while protecting the acting and last active admins."""
    if getattr(actor, "role", None) != User.Role.ADMIN:
        raise AdminUserUpdateError("فقط مدیر سامانه می‌تواند کاربران را مدیریت کند.")
    if role not in User.Role.values:
        raise AdminUserUpdateError("نقش کاربر معتبر نیست.")

    with transaction.atomic():
        active_admins = list(
            User.objects.select_for_update()
            .filter(role=User.Role.ADMIN, is_active=True)
            .order_by("pk")
        )
        try:
            user = User.objects.select_for_update().get(pk=user_id)
        except User.DoesNotExist as error:
            raise User.DoesNotExist("کاربر پیدا نشد.") from error

        if user.pk == actor.pk and (role != User.Role.ADMIN or not is_active):
            raise AdminUserUpdateError("نمی‌توانید نقش یا وضعیت حساب خود را تغییر دهید.")

        removing_active_admin = (
            user.role == User.Role.ADMIN
            and user.is_active
            and (role != User.Role.ADMIN or not is_active)
        )
        if removing_active_admin and len(active_admins) <= 1:
            raise AdminUserUpdateError(
                "امکان غیرفعال‌سازی یا تنزل آخرین مدیر فعال وجود ندارد."
            )

        became_organizer = (
            user.role != User.Role.ORGANIZER and role == User.Role.ORGANIZER
        )
        if role != User.Role.STUDENT:
            user.organizer_requested = False
        set_user_role(user, role)
        if became_organizer:
            _notify_organizer_granted(user)
        user.is_active = is_active
        user.save(update_fields=("is_active",))
        return user
