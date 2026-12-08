from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration
from events.services.registration_service import register_for_event
from events.tests.factories import make_event, make_organizer, make_student


class AdminDashboardTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="dashboard_admin",
            email="dashboard-admin@example.com",
            password="test-password",
        )
        self.client.force_login(self.admin)

    def test_dashboard_pages_require_admin_role(self):
        self.client.force_login(make_student())
        event = make_event(make_organizer())
        urls = (
            reverse("management_dashboard"),
            reverse("management_users"),
            reverse(
                "management_user_detail",
                kwargs={"user_id": self.admin.pk},
            ),
            reverse("management_events"),
            reverse(
                "management_event_detail",
                kwargs={"event_id": event.pk},
            ),
            reverse(
                "management_event_edit",
                kwargs={"event_id": event.pk},
            ),
        )
        for url in urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 403)

    def test_user_search_role_filter_and_pagination(self):
        User.objects.create_user(
            username="search_student",
            email="search@example.com",
            password="test-password",
            first_name="Ada",
            last_name="Lovelace",
        )
        users = [
            User(
                username="page_user_{:02d}".format(index),
                password="!",
                role=User.Role.STUDENT,
            )
            for index in range(22)
        ]
        User.objects.bulk_create(users)

        response = self.client.get(
            reverse("management_users"),
            {"q": "Ada Lovelace", "role": User.Role.STUDENT},
        )
        self.assertContains(response, "search_student")
        self.assertEqual(
            [user.username for user in response.context["page_obj"].object_list],
            ["search_student"],
        )

        paginated = self.client.get(reverse("management_users"))
        self.assertTrue(paginated.context["page_obj"].has_next())
        self.assertEqual(paginated.context["page_obj"].paginator.per_page, 20)

    def test_admin_can_change_user_role_and_active_state(self):
        student = make_student()
        response = self.client.post(
            reverse(
                "management_user_detail",
                kwargs={"user_id": student.pk},
            ),
            {"role": User.Role.ORGANIZER},
        )
        self.assertRedirects(
            response,
            reverse(
                "management_user_detail",
                kwargs={"user_id": student.pk},
            ),
        )
        student.refresh_from_db()
        self.assertEqual(student.role, User.Role.ORGANIZER)
        self.assertFalse(student.is_active)

        response = self.client.post(
            reverse(
                "management_user_detail",
                kwargs={"user_id": student.pk},
            ),
            {"role": User.Role.ORGANIZER, "is_active": "on"},
        )
        self.assertRedirects(
            response,
            reverse(
                "management_user_detail",
                kwargs={"user_id": student.pk},
            ),
        )
        student.refresh_from_db()
        self.assertTrue(student.is_active)

    def test_admin_cannot_demote_or_deactivate_self(self):
        response = self.client.post(
            reverse(
                "management_user_detail",
                kwargs={"user_id": self.admin.pk},
            ),
            {"role": User.Role.STUDENT},
        )
        self.assertEqual(response.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, User.Role.ADMIN)
        self.assertTrue(self.admin.is_active)

    def test_last_active_admin_cannot_be_demoted_or_deactivated(self):
        from accounts.services import (
            AdminUserUpdateError,
            update_user_as_admin,
        )

        inactive_actor = User.objects.create(
            username="inactive_admin_actor",
            role=User.Role.ADMIN,
            is_active=False,
            is_staff=True,
            is_superuser=True,
            password="!",
        )
        self.client.force_login(self.admin)
        with self.assertRaises(AdminUserUpdateError):
            update_user_as_admin(
                inactive_actor,
                self.admin.pk,
                User.Role.ORGANIZER,
                False,
            )
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)
        self.assertEqual(self.admin.role, User.Role.ADMIN)

    def test_event_admin_search_details_and_capacity_edit_promotes_waitlist(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        first = make_student()
        waiter = make_student()
        register_for_event(first, event.pk)
        waitlisted_registration = register_for_event(waiter, event.pk)

        list_response = self.client.get(
            reverse("management_events"),
            {"q": organizer.username, "category": Event.Category.WORKSHOP},
        )
        self.assertContains(list_response, event.title)

        detail_url = reverse(
            "management_event_detail",
            kwargs={"event_id": event.pk},
        )
        self.assertContains(self.client.get(detail_url), organizer.username)

        start_time = timezone.localtime(
            timezone.now() + timedelta(days=3),
        ).replace(second=0, microsecond=0)
        response = self.client.post(
            reverse(
                "management_event_edit",
                kwargs={"event_id": event.pk},
            ),
            {
                "title": event.title,
                "description": event.description,
                "category": event.category,
                "start_time": start_time.strftime("%Y-%m-%dT%H:%M"),
                "end_time": (start_time + timedelta(hours=2)).strftime(
                    "%Y-%m-%dT%H:%M",
                ),
                "location": event.location,
                "capacity": "2",
            },
        )
        self.assertRedirects(response, detail_url)
        event.refresh_from_db()
        waitlisted_registration.refresh_from_db()
        self.assertEqual(event.capacity, 2)
        self.assertEqual(
            waitlisted_registration.status,
            Registration.Status.CONFIRMED,
        )

        rejected = self.client.post(
            reverse(
                "management_event_edit",
                kwargs={"event_id": event.pk},
            ),
            {
                "title": event.title,
                "description": event.description,
                "category": event.category,
                "start_time": start_time.strftime("%Y-%m-%dT%H:%M"),
                "end_time": (start_time + timedelta(hours=2)).strftime(
                    "%Y-%m-%dT%H:%M",
                ),
                "location": event.location,
                "capacity": "1",
            },
        )
        self.assertContains(
            rejected,
            "ظرفیت نمی‌تواند از تعداد ثبت‌نام‌های تأییدشده کمتر باشد.",
        )
        event.refresh_from_db()
        self.assertEqual(event.capacity, 2)

    def test_event_list_filters_status_and_paginates(self):
        organizer = make_organizer()
        start_time = timezone.now() + timedelta(days=4)
        events = [
            Event(
                title="Managed event {:02d}".format(index),
                description="Description",
                category=Event.Category.WORKSHOP,
                start_time=start_time,
                end_time=start_time + timedelta(hours=1),
                location="Campus",
                capacity=10,
                organizer=organizer,
                is_cancelled=index == 0,
            )
            for index in range(21)
        ]
        Event.objects.bulk_create(events)

        response = self.client.get(
            reverse("management_events"),
            {"status": "cancelled"},
        )
        self.assertEqual(
            [event.title for event in response.context["page_obj"].object_list],
            ["Managed event 00"],
        )

        all_events = self.client.get(reverse("management_events"))
        self.assertTrue(all_events.context["page_obj"].has_next())
        self.assertEqual(
            all_events.context["page_obj"].paginator.per_page,
            20,
        )

    def test_admin_can_delete_event_without_registrations_after_confirmation(self):
        event = make_event(make_organizer())
        detail_url = reverse(
            "management_event_detail",
            kwargs={"event_id": event.pk},
        )
        self.assertContains(
            self.client.get(detail_url),
            "confirm-event-delete",
        )

        delete_url = reverse(
            "management_event_delete",
            kwargs={"event_id": event.pk},
        )
        self.assertEqual(self.client.get(delete_url).status_code, 405)

        missing_confirmation = self.client.post(delete_url)
        self.assertRedirects(missing_confirmation, detail_url)
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())

        response = self.client.post(
            delete_url,
            {"confirm_delete": "yes"},
            follow=True,
        )
        self.assertRedirects(response, reverse("management_events"))
        self.assertContains(response, "رویداد با موفقیت حذف شد.")
        self.assertFalse(Event.objects.filter(pk=event.pk).exists())

    def test_event_with_registrations_cannot_be_permanently_deleted(self):
        event = make_event(make_organizer())
        registration = register_for_event(make_student(), event.pk)
        detail_url = reverse(
            "management_event_detail",
            kwargs={"event_id": event.pk},
        )
        detail_response = self.client.get(detail_url)
        self.assertContains(detail_response, "این رویداد ثبت‌نام دارد")
        self.assertNotContains(detail_response, "confirm-event-delete")

        response = self.client.post(
            reverse(
                "management_event_delete",
                kwargs={"event_id": event.pk},
            ),
            {"confirm_delete": "yes"},
            follow=True,
        )
        self.assertContains(
            response,
            "این رویداد ثبت‌نام دارد و قابل حذف نیست؛ آن را لغو کنید.",
        )
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())
        self.assertTrue(
            Registration.objects.filter(pk=registration.pk).exists()
        )

    def test_non_admin_cannot_delete_events(self):
        event = make_event(make_organizer())
        self.client.force_login(make_student())

        response = self.client.post(
            reverse(
                "management_event_delete",
                kwargs={"event_id": event.pk},
            ),
            {"confirm_delete": "yes"},
        )

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())
