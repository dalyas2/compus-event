"""File formats produced for download: iCalendar, CSV, and QR images."""
import csv
from datetime import timezone as dt_timezone
from urllib.parse import urlencode

import segno
from django.utils import timezone

from events.jalali import format_jalali
from events.models import Registration

_STAMP = "%Y%m%dT%H%M%SZ"


def _utc(value):
    return value.astimezone(dt_timezone.utc).strftime(_STAMP)


def _escape_ics(text):
    text = text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return text.replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n")


def _fold(line):
    """Fold a content line at 75 octets without splitting a UTF-8 character."""
    parts, current, size = [], "", 0
    for character in line:
        width = len(character.encode("utf-8"))
        if size + width > 74:
            parts.append(current)
            current, size = "", 0
        current += character
        size += width
    parts.append(current)
    return "\r\n ".join(parts)


def build_ics(event, page_url, host):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Campus Events//FA",
        "METHOD:PUBLISH",
        "BEGIN:VEVENT",
        f"UID:event-{event.pk}@{host}",
        f"DTSTAMP:{_utc(timezone.now())}",
        f"DTSTART:{_utc(event.start_time)}",
        f"DTEND:{_utc(event.end_time)}",
        f"SUMMARY:{_escape_ics(event.title)}",
        f"DESCRIPTION:{_escape_ics(event.description)}",
        f"LOCATION:{_escape_ics(event.location)}",
        f"URL:{page_url}",
        f"STATUS:{'CANCELLED' if event.is_cancelled else 'CONFIRMED'}",
        "END:VEVENT",
        "END:VCALENDAR",
    ]
    return "\r\n".join(_fold(line) for line in lines) + "\r\n"


def google_calendar_url(event):
    query = urlencode(
        {
            "action": "TEMPLATE",
            "text": event.title,
            "dates": f"{_utc(event.start_time)}/{_utc(event.end_time)}",
            "details": event.description[:500],
            "location": event.location,
        }
    )
    return f"https://calendar.google.com/calendar/render?{query}"


def _safe_cell(value):
    """Stop spreadsheet programs from running user text as a formula."""
    text = str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def write_attendees_csv(stream, registrations):
    # The byte-order mark makes Excel read Persian text correctly.
    stream.write("\ufeff")
    writer = csv.writer(stream)
    writer.writerow(
        ["ردیف", "نام", "نام کاربری", "رایانامه", "وضعیت", "زمان ثبت‌نام", "حضور"]
    )
    for number, registration in enumerate(registrations, start=1):
        user = registration.user
        attended = registration.checked_in_at is not None
        writer.writerow(
            [
                number,
                _safe_cell(user.get_full_name()),
                _safe_cell(user.username),
                _safe_cell(user.email),
                Registration.Status(registration.status).label,
                format_jalali(registration.created_at),
                "حاضر" if attended else "",
            ]
        )


def qr_svg(text):
    return segno.make(text, error="m").svg_inline(
        scale=6,
        border=2,
        dark="#1b1a4b",
        light="#ffffff",
        omitsize=True,
    )
