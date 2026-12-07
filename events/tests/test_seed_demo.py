from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration


class SeedDemoCommandTests(TestCase):
    def test_command_is_idempotent_and_creates_expected_demo_data(self):
        output = StringIO()
        call_command("seed_demo", stdout=output)
        before = timezone.now()
        call_command("seed_demo", stdout=StringIO())
        self.assertIn("admin_demo", output.getvalue())
        self.assertIn("demo12345", output.getvalue())

        expected_roles = {
            "admin_demo": User.Role.ADMIN,
            "organizer_demo": User.Role.ORGANIZER,
            "student_demo": User.Role.STUDENT,
            "student2_demo": User.Role.STUDENT,
        }
        for username, role in expected_roles.items():
            with self.subTest(username=username):
                user = User.objects.get(username=username)
                self.assertEqual(user.role, role)
                self.assertTrue(user.check_password("demo12345"))
                self.assertEqual(user.is_staff, role == User.Role.ADMIN)
                self.assertEqual(user.is_superuser, role == User.Role.ADMIN)

        self.assertEqual(User.objects.count(), 4)
        self.assertEqual(Event.objects.count(), 8)
        self.assertEqual(
            set(Event.objects.values_list("category", flat=True)),
            set(Event.Category.values),
        )

        full_event = Event.objects.get(title="Demo: Full Workshop")
        self.assertEqual(full_event.capacity, 1)
        self.assertEqual(
            full_event.registrations.filter(
                status=Registration.Status.CONFIRMED,
            ).count(),
            1,
        )
        self.assertEqual(
            full_event.registrations.filter(
                status=Registration.Status.WAITLISTED,
            ).count(),
            1,
        )

        cancelled_event = Event.objects.get(title="Demo: Cancelled Competition")
        self.assertTrue(cancelled_event.is_cancelled)
        self.assertTrue(
            cancelled_event.registrations.filter(
                user__username="student_demo",
            ).exists(),
        )

        started_event = Event.objects.get(title="Demo: Started Scientific Visit")
        self.assertLess(started_event.start_time, before)
        self.assertTrue(
            started_event.registrations.filter(
                user__username="student_demo",
            ).exists(),
        )

        free_event = Event.objects.get(title="Demo: Open Seminar")
        self.assertGreaterEqual(free_event.capacity, 50)
        self.assertFalse(free_event.registrations.exists())
        for event in Event.objects.exclude(pk=started_event.pk):
            with self.subTest(event=event.title):
                self.assertGreaterEqual(
                    event.start_time,
                    before + timedelta(days=30) - timedelta(seconds=5),
                )
                self.assertLessEqual(
                    event.start_time,
                    before + timedelta(days=120) + timedelta(seconds=5),
                )
