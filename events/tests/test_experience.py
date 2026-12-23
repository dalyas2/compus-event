"""Tests for deadlines, tickets, attendance, feedback, notifications, and exports."""
import csv
from datetime import datetime, timedelta
from io import StringIO
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from events import jalali
from events.exports import build_ics
from events.models import Event, Feedback, Notification, Registration
from events.services.attendance_service import save_feedback, set_attendance
from events.services.event_service import (
    announce_to_registrants,
    cancel_event,
    create_event,
    update_event,
)
from events.services.exceptions import (
    CheckInError,
    FeedbackNotAllowedError,
    InvalidEventDataError,
    PermissionDeniedError,
    RegistrationClosedError,
)
from events.services.registration_service import (
    cancel_registration,
    register_for_event,
)
from events.tests.factories import make_event, make_organizer, make_student


def move_event(event, start_offset, length=timedelta(hours=1)):
    """Shift an event in time after people have registered for it."""
    start = timezone.now() + start_offset
    Event.objects.filter(pk=event.pk).update(start_time=start, end_time=start + length)
    event.refresh_from_db()


class DeadlineTests(TestCase):
    def test_r8_registration_closes_at_deadline_but_cancelling_stays_open(self):
        event = make_event(make_organizer())
        student = make_student()
        register_for_event(student, event.pk)
        event.registration_deadline = timezone.now() - timedelta(minutes=1)
        event.save()
        with self.assertRaises(RegistrationClosedError):
            register_for_event(make_student(), event.pk)
        cancel_registration(student, event.pk)
        self.assertFalse(event.registrations.exists())

    def test_r8_deadline_cannot_be_after_start(self):
        organizer = make_organizer()
        event = make_event(organizer)
        late = event.start_time + timedelta(minutes=1)
        with self.assertRaises(InvalidEventDataError):
            update_event(organizer, event.pk, registration_deadline=late)
        with self.assertRaises(InvalidEventDataError):
            create_event(
                organizer,
                title="x",
                description="x",
                category=Event.Category.OTHER,
                start_time=event.start_time,
                end_time=event.end_time,
                location="x",
                capacity=1,
                registration_deadline=late,
            )

    def test_closed_event_page_hides_register_button_and_explains_why(self):
        event = make_event(
            make_organizer(),
            registration_deadline=timezone.now() - timedelta(hours=1),
        )
        self.client.force_login(make_student())
        response = self.client.get(reverse("event_detail", args=[event.pk]))
        self.assertNotContains(response, reverse("register_for_event", args=[event.pk]))
        self.assertContains(response, "مهلت ثبت‌نام به پایان رسیده است.")

    def test_started_event_offers_neither_register_nor_cancel(self):
        event = make_event(make_organizer())
        student = make_student()
        register_for_event(student, event.pk)
        move_event(event, -timedelta(minutes=5))
        for user in (student, make_student()):
            self.client.force_login(user)
            response = self.client.get(reverse("event_detail", args=[event.pk]))
            self.assertIsNone(response.context["registration_action"])


class NotificationTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer()
        self.first, self.second = make_student(), make_student()
        self.event = make_event(self.organizer, capacity=1)
        register_for_event(self.first, self.event.pk)
        register_for_event(self.second, self.event.pk)

    def kinds(self, user):
        return list(user.notifications.values_list("kind", flat=True))

    def test_promoted_student_is_notified(self):
        cancel_registration(self.first, self.event.pk)
        self.assertEqual(self.kinds(self.second), [Notification.Kind.PROMOTED])
        self.assertEqual(self.kinds(self.first), [])

    def test_cancelled_event_notifies_everyone_registered(self):
        cancel_event(self.organizer, self.event.pk)
        for user in (self.first, self.second):
            self.assertEqual(self.kinds(user), [Notification.Kind.CANCELLED])

    def test_only_schedule_or_place_changes_notify(self):
        update_event(self.organizer, self.event.pk, description="New text")
        self.assertEqual(self.kinds(self.first), [])
        update_event(self.organizer, self.event.pk, location="Hall B")
        self.assertEqual(self.kinds(self.first), [Notification.Kind.UPDATED])

    def test_announcement_requires_event_owner(self):
        with self.assertRaises(PermissionDeniedError):
            announce_to_registrants(make_organizer(), self.event.pk, "Hi")
        self.assertEqual(
            announce_to_registrants(self.organizer, self.event.pk, "Hi"),
            2,
        )

    def test_page_shows_only_own_notifications_and_marks_them_read(self):
        cancel_registration(self.first, self.event.pk)
        self.client.force_login(self.first)
        self.assertNotContains(
            self.client.get(reverse("notifications")),
            self.event.title,
        )
        self.client.force_login(self.second)
        response = self.client.get(reverse("notifications"))
        self.assertContains(response, self.event.title)
        self.assertEqual(response.context["unread_notifications"], 1)
        self.client.post(reverse("notifications"))
        self.assertFalse(self.second.notifications.filter(is_read=False).exists())

    def test_notifications_require_login(self):
        self.assertEqual(self.client.get(reverse("notifications")).status_code, 302)

    @override_settings(NOTIFY_BY_EMAIL=True)
    def test_email_goes_to_each_person_separately_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            cancel_event(self.organizer, self.event.pk)
        self.assertEqual(
            sorted(message.to for message in mail.outbox),
            sorted([[self.first.email], [self.second.email]]),
        )

    @override_settings(NOTIFY_BY_EMAIL=True)
    def test_mail_failure_does_not_undo_cancellation(self):
        with (
            patch(
                "events.services.notification_service.get_connection",
                side_effect=OSError,
            ),
            self.assertLogs("events.services.notification_service", "ERROR"),
            self.captureOnCommitCallbacks(execute=True),
        ):
            cancel_event(self.organizer, self.event.pk)
        self.event.refresh_from_db()
        self.assertTrue(self.event.is_cancelled)


class AttendanceTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer()
        self.student, self.waiting = make_student(), make_student()
        self.event = make_event(self.organizer, capacity=1)
        self.ticket = register_for_event(self.student, self.event.pk)
        self.waitlisted = register_for_event(self.waiting, self.event.pk)

    def test_r9_check_in_opens_two_hours_before_start(self):
        with self.assertRaises(CheckInError):
            set_attendance(self.organizer, self.ticket.ticket_code)
        move_event(self.event, timedelta(hours=1))
        set_attendance(self.organizer, self.ticket.ticket_code)
        self.ticket.refresh_from_db()
        self.assertIsNotNone(self.ticket.checked_in_at)
        with self.assertRaises(CheckInError):
            set_attendance(self.organizer, self.ticket.ticket_code)

    def test_r9_waitlisted_ticket_is_rejected(self):
        move_event(self.event, timedelta(hours=1))
        with self.assertRaises(CheckInError):
            set_attendance(self.organizer, self.waitlisted.ticket_code)

    def test_other_organizers_and_students_cannot_check_in(self):
        move_event(self.event, timedelta(hours=1))
        url = reverse("check_in_ticket", args=[self.ticket.ticket_code])
        for user in (make_organizer(), self.student):
            self.client.force_login(user)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(self.client.post(url).status_code, 403)
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.checked_in_at)

    def test_opening_a_scanned_ticket_does_not_check_in_until_confirmed(self):
        move_event(self.event, timedelta(hours=1))
        url = reverse("check_in_ticket", args=[self.ticket.ticket_code])
        self.client.force_login(self.organizer)
        self.assertContains(self.client.get(url), self.student.username)
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.checked_in_at)
        self.client.post(url)
        self.ticket.refresh_from_db()
        self.assertIsNotNone(self.ticket.checked_in_at)
        self.client.post(url, {"undo": "1"})
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.checked_in_at)

    def test_code_form_accepts_code_or_link_and_survives_garbage(self):
        move_event(self.event, timedelta(hours=1))
        self.client.force_login(self.organizer)
        url = reverse("event_check_in", args=[self.event.pk])
        response = self.client.post(url, {"code": "not-a-code"}, follow=True)
        self.assertContains(response, "کد بلیت درست وارد نشده است.")
        self.client.post(
            url,
            {"code": f"https://x.test/events/checkin/{self.ticket.ticket_code}/"},
        )
        self.ticket.refresh_from_db()
        self.assertIsNotNone(self.ticket.checked_in_at)

    def test_check_in_ignores_external_next_url(self):
        move_event(self.event, timedelta(hours=1))
        self.client.force_login(self.organizer)
        url = reverse("check_in_ticket", args=[self.ticket.ticket_code])
        response = self.client.post(url, {"next": "https://evil.example/"})
        self.assertRedirects(response, url)

    def test_ticket_is_only_for_confirmed_owner(self):
        url = reverse("event_ticket", args=[self.event.pk])
        self.client.force_login(self.student)
        self.assertContains(self.client.get(url), str(self.ticket.ticket_code))
        self.client.force_login(self.waiting)
        self.assertEqual(self.client.get(url).status_code, 404)


class FeedbackTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer()
        self.student = make_student()
        self.event = make_event(self.organizer)
        register_for_event(self.student, self.event.pk)

    def test_r10_feedback_needs_a_finished_event_and_a_confirmed_registration(self):
        with self.assertRaises(FeedbackNotAllowedError):
            save_feedback(self.student, self.event.pk, 5)
        move_event(self.event, -timedelta(days=1))
        with self.assertRaises(FeedbackNotAllowedError):
            save_feedback(make_student(), self.event.pk, 5)
        save_feedback(self.student, self.event.pk, 2, "ok")
        save_feedback(self.student, self.event.pk, 4, "better")
        self.assertEqual(Feedback.objects.get().rating, 4)

    def test_feedback_is_shown_without_the_author(self):
        move_event(self.event, -timedelta(days=1))
        self.client.force_login(self.student)
        url = reverse("event_feedback", args=[self.event.pk])
        self.client.post(url, {"rating": "9"})
        self.assertFalse(Feedback.objects.exists())
        self.client.post(url, {"rating": "4", "comment": "<b>Useful</b>"})
        self.client.logout()
        response = self.client.get(reverse("event_detail", args=[self.event.pk]))
        self.assertContains(response, "&lt;b&gt;Useful&lt;/b&gt;")
        self.assertNotContains(response, self.student.username)


class DiscoveryTests(TestCase):
    def setUp(self):
        self.organizer = make_organizer()

    def titles(self, **params):
        response = self.client.get(reverse("event_list"), params)
        return [event.title for event in response.context["page_obj"]]

    def test_filters_by_period_availability_and_place(self):
        now = timezone.now()
        make_event(self.organizer, title="Soon", location="Library")
        far = now + timedelta(days=60)
        make_event(
            self.organizer,
            title="Far",
            start_time=far,
            end_time=far + timedelta(hours=1),
        )
        full = make_event(self.organizer, title="Full", capacity=1)
        register_for_event(make_student(), full.pk)
        past = make_event(self.organizer, title="Past")
        move_event(past, -timedelta(days=3))
        self.assertEqual(self.titles(period="week"), ["Soon", "Full"])
        self.assertEqual(self.titles(period="past"), ["Past"])
        self.assertEqual(self.titles(available="1"), ["Soon", "Far"])
        self.assertEqual(self.titles(search="Library"), ["Soon"])
        self.assertEqual(self.titles(sort="popular")[0], "Full")

    def test_calendar_places_event_on_its_jalali_day(self):
        start = timezone.make_aware(datetime(2027, 3, 21, 10, 0))
        make_event(
            self.organizer,
            title="Nowruz",
            start_time=start,
            end_time=start + timedelta(hours=1),
        )
        response = self.client.get(reverse("event_calendar"), {"month": "1406-1"})
        self.assertContains(response, "فروردین ۱۴۰۶")
        self.assertEqual(response.context["month_events"][0]["number"], 1)
        for bad in ("1405-13", "abc", "1-1", "9999999-1", "1405-1-1"):
            with self.subTest(month=bad):
                response = self.client.get(reverse("event_calendar"), {"month": bad})
                self.assertEqual(response.status_code, 404)

    def test_jalali_formatting_uses_local_time(self):
        value = datetime.fromisoformat("2026-12-22T21:00:00+00:00")
        with timezone.override("Asia/Tehran"):
            self.assertEqual(
                jalali.format_jalali(value),
                "چهارشنبه ۲ دی ۱۴۰۵، ساعت ۰۰:۳۰",
            )

    def test_saving_is_a_toggle_for_students_only(self):
        event = make_event(self.organizer)
        url = reverse("toggle_saved_event", args=[event.pk])
        self.client.force_login(self.organizer)
        self.assertEqual(self.client.post(url).status_code, 403)
        student = make_student()
        self.client.force_login(student)
        self.client.post(url)
        self.assertContains(self.client.get(reverse("saved_events")), event.title)
        self.client.post(url)
        self.assertFalse(student.saved_events.exists())

    def test_cards_show_own_state_and_saving_returns_to_the_list(self):
        event = make_event(self.organizer)
        student = make_student()
        register_for_event(student, event.pk)
        self.client.force_login(student)
        url = reverse("event_list")
        self.assertContains(self.client.get(url), "ثبت‌نام کرده‌اید")
        save_url = reverse("toggle_saved_event", args=[event.pk])
        self.assertRedirects(self.client.post(save_url, {"next": url}), url)
        self.assertTrue(self.client.get(url).context["page_obj"][0].is_saved)
        self.assertRedirects(
            self.client.post(save_url, {"next": "//evil.example"}),
            reverse("event_detail", args=[event.pk]),
        )
        self.client.logout()
        self.assertNotContains(self.client.get(url), "ثبت‌نام کرده‌اید")

    def test_homepage_calendar_accepts_a_month_and_rejects_invalid_ones(self):
        response = self.client.get("/", {"month": "1406-2"})
        self.assertContains(response, "اردیبهشت ۱۴۰۶")
        self.assertEqual(self.client.get("/", {"month": "1406-20"}).status_code, 404)

    def test_online_link_is_visible_only_to_confirmed_students(self):
        event = make_event(self.organizer, online_url="https://meet.example/abc")
        url = reverse("event_detail", args=[event.pk])
        student = make_student()
        self.assertNotContains(self.client.get(url), event.online_url)
        self.client.force_login(student)
        self.assertNotContains(self.client.get(url), event.online_url)
        register_for_event(student, event.pk)
        self.assertContains(self.client.get(url), event.online_url)

    def test_public_support_pages_respond(self):
        make_event(self.organizer)
        for path in ("/", "/robots.txt", "/sitemap.xml"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)


class ExportTests(TestCase):
    def test_csv_is_owner_only_and_neutralizes_formulas(self):
        organizer, student = make_organizer(), make_student()
        student.first_name = "=HYPERLINK(1)"
        student.save()
        event = make_event(organizer)
        register_for_event(student, event.pk)
        url = reverse("event_attendees_csv", args=[event.pk])
        self.client.force_login(make_organizer())
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(organizer)
        text = self.client.get(url).content.decode("utf-8-sig")
        rows = list(csv.reader(StringIO(text)))
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[1][1].startswith("'="))

    def test_ics_escapes_text_and_folds_long_lines(self):
        event = make_event(make_organizer(), title="کارگاه، بخش; اول " * 8)
        content = build_ics(event, "https://x.test/", "x.test")
        for line in content.split("\r\n"):
            self.assertLessEqual(len(line.encode()), 75)
        unfolded = content.replace("\r\n ", "")
        self.assertIn("\\; اول", unfolded)
        self.assertIn("DTSTART:", unfolded)

    def test_copying_prefills_only_own_events(self):
        organizer = make_organizer()
        own = make_event(organizer, title="Mine")
        other = make_event(make_organizer(), title="Theirs")
        self.client.force_login(organizer)
        url = reverse("create_event")
        self.assertContains(self.client.get(url, {"copy": own.pk}), "Mine")
        self.assertNotContains(self.client.get(url, {"copy": other.pk}), "Theirs")
        self.assertEqual(self.client.get(url, {"copy": "x"}).status_code, 200)
        self.assertEqual(self.client.get(url, {"copy": "9" * 40}).status_code, 200)


class SeedFullTests(TestCase):
    @override_settings(DEBUG=True)
    def test_full_demo_data_is_idempotent(self):
        from django.core.management import call_command

        call_command("seed_demo", "--full", stdout=StringIO())
        counts = Event.objects.count(), Notification.objects.count()
        call_command("seed_demo", "--full", stdout=StringIO())
        self.assertEqual(
            counts,
            (Event.objects.count(), Notification.objects.count()),
        )
        self.assertEqual(
            Registration.objects.filter(checked_in_at__isnull=False).count(),
            1,
        )
