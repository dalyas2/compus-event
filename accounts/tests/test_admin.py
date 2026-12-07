from datetime import timedelta

from django.contrib import admin
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.services import set_user_role
from events.models import Event


class AdminPanelTests(TestCase):
    def test_student_and_organizer_cannot_access_admin(self):
        student = User.objects.create_user(
            username="student",
            password="test-password",
            role=User.Role.STUDENT,
        )
        organizer = User.objects.create_user(
            username="organizer",
            password="test-password",
            role=User.Role.ORGANIZER,
        )
        User.objects.filter(pk=organizer.pk).update(is_staff=True)

        for user in (student, organizer):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(reverse("admin:index"))
                self.assertEqual(response.status_code, 302)
                self.assertIn("/admin/login/", response["Location"])

    def test_admin_can_access_admin_and_sees_navbar_link(self):
        admin_user = User.objects.create_superuser(
            username="campus_admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin_user)

        admin_response = self.client.get(reverse("admin:index"))
        navbar_response = self.client.get(reverse("event_list"))

        self.assertEqual(admin_response.status_code, 200)
        self.assertContains(navbar_response, "Admin panel")
        self.assertContains(navbar_response, reverse("admin:index"))

    def test_non_admin_navbar_does_not_show_admin_panel_link(self):
        student = User.objects.create_user(
            username="navbar_student",
            password="test-password",
            role=User.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse("event_list"))

        self.assertNotContains(response, "Admin panel")

    def test_role_is_a_single_required_field_and_service_syncs_staff_status(self):
        role_field = User._meta.get_field("role")
        user = User.objects.create_user(
            username="role_change",
            password="test-password",
            role=User.Role.STUDENT,
        )

        self.assertFalse(role_field.blank)
        self.assertFalse(role_field.null)
        self.assertFalse(user.is_staff)

        set_user_role(user, User.Role.ADMIN)
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)
        set_user_role(user, User.Role.ORGANIZER)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_grant_organizer_action_allows_user_to_create_event(self):
        admin_user = User.objects.create_superuser(
            username="action_admin",
            email="action-admin@example.com",
            password="test-password",
        )
        student = User.objects.create_user(
            username="promoted_student",
            email="student@example.com",
            password="test-password",
            role=User.Role.STUDENT,
            organizer_requested=True,
        )
        existing_organizer = User.objects.create_user(
            username="existing_organizer",
            password="test-password",
            role=User.Role.ORGANIZER,
        )
        self.client.force_login(admin_user)

        action_response = self.client.post(
            reverse("admin:accounts_user_changelist"),
            {
                "action": "grant_organizer_role_action",
                "_selected_action": [str(student.pk), str(existing_organizer.pk)],
            },
        )

        self.assertEqual(action_response.status_code, 302)
        student.refresh_from_db()
        existing_organizer.refresh_from_db()
        self.assertEqual(student.role, User.Role.ORGANIZER)
        self.assertFalse(student.is_staff)
        self.assertFalse(student.organizer_requested)
        self.assertEqual(existing_organizer.role, User.Role.ORGANIZER)

        self.client.force_login(student)
        start_time = timezone.localtime(
            timezone.now() + timedelta(days=5),
        ).replace(second=0, microsecond=0)
        create_response = self.client.post(
            reverse("create_event"),
            {
                "title": "New organizer event",
                "description": "Created after promotion",
                "category": Event.Category.WORKSHOP,
                "start_time": start_time.strftime("%Y-%m-%dT%H:%M"),
                "end_time": (start_time + timedelta(hours=1)).strftime(
                    "%Y-%m-%dT%H:%M",
                ),
                "location": "Campus",
                "capacity": "5",
            },
        )

        event = Event.objects.get(title="New organizer event")
        self.assertEqual(event.organizer, student)
        self.assertEqual(create_response.status_code, 302)
