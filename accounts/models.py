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
        STUDENT = "STUDENT", "دانشجو"
        ORGANIZER = "ORGANIZER", "برگزارکننده"
        ADMIN = "ADMIN", "مدیر سامانه"

    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.STUDENT,
        verbose_name="نقش",
        blank=False,
        null=False,
    )
    organizer_requested = models.BooleanField(
        default=False,
        verbose_name="درخواست دسترسی برگزارکنندگی",
    )

    objects = UserManager()

    class Meta:
        verbose_name = "کاربر"
        verbose_name_plural = "کاربران"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    role__in=(
                        "STUDENT",
                        "ORGANIZER",
                        "ADMIN",
                    )
                ),
                name="user_role_valid",
            ),
        ]
