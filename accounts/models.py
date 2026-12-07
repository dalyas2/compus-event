from django.contrib.auth.models import AbstractUser, UserManager as DjangoUserManager
from django.db import models


class UserManager(DjangoUserManager):
    def create_user(self, username, email=None, password=None, **extra_fields):
        user = super().create_user(
            username,
            email=email,
            password=password,
            **extra_fields,
        )
        from accounts.services import set_user_role

        return set_user_role(user, user.role)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        extra_fields["role"] = self.model.Role.ADMIN
        user = super().create_superuser(
            username,
            email=email,
            password=password,
            **extra_fields,
        )
        from accounts.services import set_user_role

        return set_user_role(user, user.role)


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "STUDENT", "Student"
        ORGANIZER = "ORGANIZER", "Organizer"
        ADMIN = "ADMIN", "Admin"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        blank=False,
        null=False,
    )
    organizer_requested = models.BooleanField(default=False)

    objects = UserManager()
