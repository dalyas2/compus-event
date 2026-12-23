"""Tests for profiles, password flows, and organizer requests."""
import re

from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from events.models import Notification
from events.services.registration_service import register_for_event
from events.tests.factories import make_event, make_organizer, make_student

NEW_PASSWORD = "Another-strong-pass-42"


class ProfileTests(TestCase):
    def test_profile_updates_only_own_safe_fields(self):
        student = make_student()
        self.client.force_login(student)
        self.client.post(
            reverse("profile"),
            {
                "first_name": "سارا",
                "last_name": "احمدی",
                "email": "sara@example.com",
                "role": User.Role.ADMIN,
            },
        )
        student.refresh_from_db()
        self.assertEqual(student.get_full_name(), "سارا احمدی")
        self.assertEqual(student.role, User.Role.STUDENT)

    def test_email_must_be_unique_ignoring_case(self):
        other = make_student()
        self.client.force_login(make_student())
        response = self.client.post(
            reverse("profile"),
            {"email": other.email.upper()},
        )
        self.assertContains(response, "این رایانامه پیش‌تر ثبت شده است.")
        self.client.logout()
        response = self.client.post(
            reverse("signup"),
            {
                "username": "fresh",
                "email": other.email,
                "password1": NEW_PASSWORD,
                "password2": NEW_PASSWORD,
            },
        )
        self.assertContains(response, "این رایانامه پیش‌تر ثبت شده است.")
        self.assertFalse(User.objects.filter(username="fresh").exists())

    def test_password_change_and_reset(self):
        student = make_student()
        self.client.force_login(student)
        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "test-password",
                "new_password1": NEW_PASSWORD,
                "new_password2": NEW_PASSWORD,
            },
        )
        self.assertRedirects(response, reverse("profile"))
        self.client.logout()

        self.client.post(reverse("password_reset"), {"email": student.email})
        link = re.search(r"http://testserver(\S+)", mail.outbox[0].body).group(1)
        page = self.client.get(link, follow=True)
        final = NEW_PASSWORD + "x"
        response = self.client.post(
            page.redirect_chain[-1][0],
            {"new_password1": final, "new_password2": final},
        )
        self.assertRedirects(response, reverse("password_reset_complete"))
        student.refresh_from_db()
        self.assertTrue(student.check_password(final))

    @override_settings(PASSWORD_RESET_ENABLED=False)
    def test_reset_link_is_hidden_when_email_cannot_be_sent(self):
        self.assertNotContains(
            self.client.get(reverse("login")),
            reverse("password_reset"),
        )


class OrganizerRequestTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="boss",
            email="boss@example.com",
            password="test-password",
        )
        self.student = make_student()
        self.client.force_login(self.student)
        self.client.post(reverse("request_organizer"))
        self.student.refresh_from_db()

    def decide(self, decision):
        return self.client.post(
            reverse("management_requests"),
            {"user_id": self.student.pk, "decision": decision},
        )

    def test_students_cannot_approve_themselves(self):
        self.assertTrue(self.student.organizer_requested)
        self.assertEqual(self.decide("approve").status_code, 403)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Role.STUDENT)

    def test_admin_approves_or_rejects_and_student_is_told(self):
        self.client.force_login(self.admin)
        self.assertContains(
            self.client.get(reverse("management_requests")),
            self.student.username,
        )
        self.decide("reject")
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Role.STUDENT)
        self.assertFalse(self.student.organizer_requested)
        self.student.organizer_requested = True
        self.student.save()
        self.decide("approve")
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, User.Role.ORGANIZER)
        self.assertEqual(
            self.student.notifications.filter(
                kind=Notification.Kind.ACCOUNT,
            ).count(),
            2,
        )

    def test_admin_can_cancel_event_with_registrations(self):
        event = make_event(make_organizer())
        register_for_event(self.student, event.pk)
        self.client.force_login(self.admin)
        self.client.post(reverse("management_event_cancel", args=[event.pk]))
        event.refresh_from_db()
        self.assertTrue(event.is_cancelled)
        self.assertEqual(event.registrations.count(), 1)

    def test_students_and_organizers_cannot_use_admin_cancel(self):
        event = make_event(make_organizer())
        for user in (self.student, event.organizer):
            self.client.force_login(user)
            response = self.client.post(
                reverse("management_event_cancel", args=[event.pk])
            )
            self.assertEqual(response.status_code, 403)
