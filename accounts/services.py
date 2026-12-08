from django.db import transaction

from accounts.models import User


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

        set_user_role(user, role)
        user.is_active = is_active
        user.save(update_fields=("is_active",))
        return user
