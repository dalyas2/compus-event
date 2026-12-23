import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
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
    registration_deadline = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="مهلت ثبت‌نام",
    )
    online_url = models.URLField(
        blank=True,
        verbose_name="پیوند جلسه آنلاین",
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
            models.CheckConstraint(
                condition=(
                    models.Q(registration_deadline__isnull=True)
                    | models.Q(registration_deadline__lte=models.F("start_time"))
                ),
                name="event_deadline_not_after_start",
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
    ticket_code = models.UUIDField(
        default=uuid.uuid4,
        unique=True,
        editable=False,
        verbose_name="کد بلیت",
    )
    checked_in_at = models.DateTimeField(
        null=True,
        blank=True,
        verbose_name="زمان ثبت حضور",
    )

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


class Feedback(models.Model):
    registration = models.OneToOneField(
        Registration,
        on_delete=models.CASCADE,
        related_name="feedback",
        verbose_name="ثبت‌نام",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        verbose_name="امتیاز",
    )
    comment = models.TextField(blank=True, max_length=1000, verbose_name="نظر")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ثبت")

    class Meta:
        verbose_name = "بازخورد"
        verbose_name_plural = "بازخوردها"
        ordering = ("-created_at", "-id")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(rating__gte=1, rating__lte=5),
                name="feedback_rating_1_to_5",
            ),
        ]

    def __str__(self):
        return f"{self.registration.event} ({self.rating})"


class SavedEvent(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_events",
        verbose_name="کاربر",
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="saves",
        verbose_name="رویداد",
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ذخیره")

    class Meta:
        verbose_name = "رویداد ذخیره‌شده"
        verbose_name_plural = "رویدادهای ذخیره‌شده"
        constraints = [
            models.UniqueConstraint(
                fields=("user", "event"),
                name="unique_saved_event_per_user",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.event}"


class Notification(models.Model):
    class Kind(models.TextChoices):
        PROMOTED = "PROMOTED", "قطعی شدن ثبت‌نام"
        CANCELLED = "CANCELLED", "لغو رویداد"
        UPDATED = "UPDATED", "تغییر رویداد"
        ANNOUNCEMENT = "ANNOUNCEMENT", "پیام برگزارکننده"
        ACCOUNT = "ACCOUNT", "حساب کاربری"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        verbose_name="کاربر",
    )
    event = models.ForeignKey(
        Event,
        on_delete=models.CASCADE,
        related_name="notifications",
        null=True,
        blank=True,
        verbose_name="رویداد",
    )
    kind = models.CharField(max_length=20, choices=Kind.choices, verbose_name="نوع")
    title = models.CharField(max_length=255, verbose_name="عنوان")
    body = models.TextField(blank=True, verbose_name="متن")
    is_read = models.BooleanField(default=False, verbose_name="خوانده‌شده")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="زمان ارسال")

    class Meta:
        verbose_name = "اعلان"
        verbose_name_plural = "اعلان‌ها"
        ordering = ("-created_at", "-id")
        indexes = [
            models.Index(fields=("user", "is_read"), name="notif_user_read_idx"),
        ]

    def __str__(self):
        return f"{self.user} - {self.title}"
