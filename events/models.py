from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Event(models.Model):
    class Category(models.TextChoices):
        WORKSHOP = "WORKSHOP", "کارگاه"
        SEMINAR = "SEMINAR", "سمینار"
        COMPETITION = "COMPETITION", "مسابقه"
        SCIENTIFIC_VISIT = "SCIENTIFIC_VISIT", "بازدید علمی"
        OTHER = "OTHER", "سایر"

    title = models.CharField(max_length=200, verbose_name="عنوان")
    description = models.TextField(verbose_name="توضیحات")
    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        verbose_name="دسته‌بندی",
    )
    start_time = models.DateTimeField(verbose_name="زمان شروع")
    end_time = models.DateTimeField(verbose_name="زمان پایان")
    location = models.CharField(max_length=255, verbose_name="مکان")
    capacity = models.PositiveIntegerField(
        validators=[MinValueValidator(1)],
        verbose_name="ظرفیت",
    )
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organized_events",
        verbose_name="برگزارکننده",
    )
    is_cancelled = models.BooleanField(default=False, verbose_name="لغوشده")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ایجاد")

    class Meta:
        verbose_name = "رویداد"
        verbose_name_plural = "رویدادها"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_time__gt=models.F("start_time")),
                name="event_end_after_start",
            ),
            models.CheckConstraint(
                condition=models.Q(capacity__gte=1),
                name="event_capacity_min_1",
            ),
        ]

    def __str__(self):
        return self.title


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "CONFIRMED", "تأییدشده"
        WAITLISTED = "WAITLISTED", "لیست انتظار"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="کاربر",
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="registrations",
        verbose_name="رویداد",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        verbose_name="وضعیت",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت‌نام")

    class Meta:
        verbose_name = "ثبت‌نام"
        verbose_name_plural = "ثبت‌نام‌ها"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "event"),
                name="unique_registration_per_user_event",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=(
                        "CONFIRMED",
                        "WAITLISTED",
                    )
                ),
                name="registration_status_valid",
            ),
        ]
        ordering = ("created_at", "id")

    def __str__(self):
        return f"{self.user} - {self.event} ({self.get_status_display()})"