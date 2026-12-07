from accounts.models import User


def set_user_role(user, role):
    """Set a valid role and synchronize Django admin staff access."""
    if role not in User.Role.values:
        raise ValueError("Invalid user role.")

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
