"""Persian (Jalali) calendar helpers shared by templates, views, and services."""
from datetime import datetime, time

import jdatetime
from django.utils import timezone

MONTH_NAMES = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)
# jdatetime weekdays start on Saturday.
WEEKDAY_NAMES = (
    "شنبه",
    "یکشنبه",
    "دوشنبه",
    "سه‌شنبه",
    "چهارشنبه",
    "پنجشنبه",
    "جمعه",
)
MIN_YEAR = 1300
MAX_YEAR = 1500

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_LATIN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def fa_digits(value):
    return str(value).translate(_FA_DIGITS)


def latin_digits(value):
    return str(value).translate(_LATIN_DIGITS)


def _local(value):
    return timezone.localtime(value) if timezone.is_aware(value) else value


def to_jalali(value):
    """Convert a datetime to a Jalali date in the active time zone."""
    return jdatetime.date.fromgregorian(date=_local(value).date())


def month_name(jalali_date):
    return MONTH_NAMES[jalali_date.month - 1]


def weekday_name(jalali_date):
    return WEEKDAY_NAMES[jalali_date.weekday()]


def format_jalali_date(value):
    day = to_jalali(value)
    return f"{weekday_name(day)} {fa_digits(day.day)} {month_name(day)} {fa_digits(day.year)}"


def format_time(value):
    return fa_digits(_local(value).strftime("%H:%M"))


def format_jalali(value):
    return f"{format_jalali_date(value)}، ساعت {format_time(value)}"


def days_until_label(value):
    """Say how far away a day is in words, for example «فردا» or «۵ روز دیگر»."""
    days = (_local(value).date() - timezone.localdate()).days
    if days < 0:
        return ""
    if days == 0:
        return "امروز"
    if days == 1:
        return "فردا"
    return f"{fa_digits(days)} روز دیگر"


def format_range(start, end):
    """Format an event span, naming the second date only when it differs."""
    if _local(start).date() == _local(end).date():
        return f"{format_jalali_date(start)}، {format_time(start)} تا {format_time(end)}"
    return f"{format_jalali(start)} تا {format_jalali(end)}"


def day_start(jalali_date):
    """Return the aware datetime at which a Jalali day begins."""
    return timezone.make_aware(datetime.combine(jalali_date.togregorian(), time.min))


def next_month(year, month):
    return (year + 1, 1) if month == 12 else (year, month + 1)


def previous_month(year, month):
    return (year - 1, 12) if month == 1 else (year, month - 1)
