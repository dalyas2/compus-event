from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.services import grant_organizer_role, set_user_role
from events.models import Event


class AdminPanelTests(TestCase):
    def test_invalid_user_role_rejected_by_database(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create(
                    username="invalid_role_user",
                    role="INVALID",
                )

    def test_student_and_organizer_cannot_access_management_dashboard(self):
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
                response = self.client.get("/admin/", follow=True)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.redirect_chain[0][0], "/management/")

    def test_admin_route_redirects_to_custom_dashboard(self):
        admin_user = User.objects.create_superuser(
            username="campus_admin",
            email="admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin_user)

        admin_response = self.client.get("/admin/")
        navbar_response = self.client.get(reverse("event_list"))

        self.assertRedirects(
            admin_response,
            reverse("management_dashboard"),
        )
        self.assertContains(navbar_response, "داشبورد مدیریت")
        self.assertContains(navbar_response, reverse("management_dashboard"))

    def test_non_admin_navbar_does_not_show_admin_panel_link(self):
        student = User.objects.create_user(
            username="navbar_student",
            password="test-password",
            role=User.Role.STUDENT,
        )
        self.client.force_login(student)

        response = self.client.get(reverse("event_list"))

        self.assertNotContains(response, "داشبورد مدیریت")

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

        updated_count = grant_organizer_role(
            User.objects.filter(pk__in=[student.pk, existing_organizer.pk])
        )
        self.assertEqual(updated_count, 1)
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
