from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from events.models import Event, Registration
from events.services.event_service import cancel_event
from events.services.registration_service import register_for_event
from events.tests.factories import make_event, make_organizer, make_student


def valid_event_form_data(**overrides):
    start_time = timezone.localtime(
        timezone.now() + timedelta(days=10),
    ).replace(second=0, microsecond=0)
    data = {
        "title": "Organizer event",
        "description": "Event description",
        "category": Event.Category.WORKSHOP,
        "start_time": start_time.strftime("%Y-%m-%dT%H:%M"),
        "end_time": (start_time + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
        "location": "Campus hall",
        "capacity": "10",
    }
    data.update(overrides)
    return data


class EventViewTests(TestCase):
    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_anonymous_user_can_access_public_homepage(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "home.html")
        self.assertContains(response, reverse("event_list"))
        self.assertContains(response, reverse("login"))
        self.assertContains(response, reverse("signup"))

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_authenticated_users_can_access_public_homepage_with_role_navigation(self):
        student = make_student()
        self.client.force_login(student)
        student_response = self.client.get(reverse("home"))

        self.assertEqual(student_response.status_code, 200)
        self.assertContains(student_response, reverse("my_events"))
        self.assertContains(student_response, reverse("event_list"))
        self.assertContains(student_response, reverse("logout"))
        self.assertNotContains(student_response, reverse("management_dashboard"))

        organizer = make_organizer()
        self.client.force_login(organizer)
        organizer_response = self.client.get(reverse("home"))
        self.assertContains(organizer_response, reverse("create_event"))
        self.assertContains(organizer_response, reverse("my_events"))

        admin_user = User.objects.create_superuser(
            username="homepage_admin",
            email="homepage-admin@example.com",
            password="test-password",
        )
        self.client.force_login(admin_user)
        admin_response = self.client.get(reverse("home"))
        self.assertContains(admin_response, reverse("management_dashboard"))
        self.assertContains(admin_response, "داشبورد مدیریت")

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_anonymous_user_can_access_public_event_list(self):
        response = self.client.get(reverse("event_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("login"))
        self.assertContains(response, reverse("event_list"))

    @override_settings(SECURE_SSL_REDIRECT=False)
    def test_anonymous_user_can_view_public_event_detail_without_registration_data(self):
        event = make_event(make_organizer())
        registrant = make_student()
        register_for_event(registrant, event.pk)

        response = self.client.get(
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, event.title)
        self.assertNotContains(response, registrant.username)
        self.assertNotContains(response, registrant.email)
        self.assertNotContains(response, "وضعیت ثبت‌نام")
        self.assertNotContains(response, "register/")
        self.assertContains(response, reverse("login"))

    def test_anonymous_user_must_log_in_before_registering(self):
        event = make_event(make_organizer())

        response = self.client.post(
            reverse("register_for_event", kwargs={"event_id": event.pk}),
        )

        self.assertRedirects(
            response,
            "{}?next={}".format(
                reverse("login"),
                reverse("register_for_event", kwargs={"event_id": event.pk}),
            ),
        )
        self.assertFalse(Registration.objects.filter(event=event).exists())

    def test_organizer_and_admin_get_403_on_register(self):
        event = make_event(make_organizer())
        users = (
            make_organizer(),
            User.objects.create_user(
                username="admin_user",
                email="admin@example.com",
                password="test-password",
                role=User.Role.ADMIN,
            ),
        )
        register_url = reverse(
            "register_for_event",
            kwargs={"event_id": event.pk},
        )

        for user in users:
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.post(register_url)
                self.assertEqual(response.status_code, 403)

    def test_student_can_register_and_sees_waitlist_position(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        register_for_event(make_student(), event.pk)
        student = make_student()
        self.client.force_login(student)

        response = self.client.post(
            reverse("register_for_event", kwargs={"event_id": event.pk}),
        )

        self.assertRedirects(
            response,
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )
        detail_response = self.client.get(
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )
        self.assertContains(detail_response, "لیست انتظار #1")

    def test_student_duplicate_registration_shows_error_without_duplicate_row(self):
        event = make_event(make_organizer())
        student = make_student()
        self.client.force_login(student)
        register_url = reverse(
            "register_for_event",
            kwargs={"event_id": event.pk},
        )

        first_response = self.client.post(register_url)
        second_response = self.client.post(register_url, follow=True)

        self.assertRedirects(
            first_response,
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )
        self.assertContains(
            second_response,
            "شما پیش‌تر برای این رویداد ثبت‌نام کرده‌اید.",
        )
        self.assertContains(second_response, "alert-danger")
        self.assertEqual(
            Registration.objects.filter(user=student, event=event).count(),
            1,
        )

    @override_settings(DEBUG=False)
    def test_unknown_event_id_returns_404_for_event_actions_and_organizer_pages(self):
        event_id = 99999999
        student = make_student()
        self.client.force_login(student)
        registration_urls = (
            reverse("register_for_event", kwargs={"event_id": event_id}),
            reverse("cancel_registration", kwargs={"event_id": event_id}),
        )
        for url in registration_urls:
            with self.subTest(url=url):
                self.assertEqual(self.client.post(url).status_code, 404)

        event_detail_response = self.client.get(
            reverse("event_detail", kwargs={"event_id": event_id}),
        )
        self.assertContains(
            event_detail_response,
            "این صفحه پیدا نشد",
            status_code=404,
        )

        organizer = make_organizer()
        self.client.force_login(organizer)
        organizer_urls = (
            (reverse("edit_event", kwargs={"event_id": event_id}), "get"),
            (reverse("event_attendees", kwargs={"event_id": event_id}), "get"),
            (reverse("cancel_event", kwargs={"event_id": event_id}), "post"),
        )
        for url, method in organizer_urls:
            with self.subTest(url=url):
                response = getattr(self.client, method)(url)
                self.assertEqual(response.status_code, 404)

    def test_event_form_rejects_end_time_before_start_time(self):
        organizer = make_organizer()
        self.client.force_login(organizer)
        start_time = timezone.localtime(
            timezone.now() + timedelta(days=10),
        ).replace(second=0, microsecond=0)

        response = self.client.post(
            reverse("create_event"),
            valid_event_form_data(
                start_time=start_time.strftime("%Y-%m-%dT%H:%M"),
                end_time=(start_time - timedelta(hours=1)).strftime(
                    "%Y-%m-%dT%H:%M",
                ),
            ),
        )

        self.assertContains(response, "زمان پایان باید پس از زمان شروع باشد.")
        self.assertFalse(Event.objects.filter(title="Organizer event").exists())

    def test_search_filters_by_title(self):
        organizer = make_organizer()
        matching = make_event(organizer, title="Quantum Lecture")
        nonmatching = make_event(organizer, title="Astronomy Workshop")
        self.client.force_login(make_student())

        response = self.client.get(
            reverse("event_list"),
            {"search": "quantum"},
        )

        self.assertContains(response, matching.title)
        self.assertNotContains(response, nonmatching.title)

    def test_public_event_list_paginates_six_and_preserves_filters(self):
        organizer = make_organizer()
        for index in range(13):
            make_event(
                organizer,
                title="Public workshop {:02d}".format(index),
                category=Event.Category.WORKSHOP,
            )

        response = self.client.get(
            reverse("event_list"),
            {"search": "Public", "category": Event.Category.WORKSHOP},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["page_obj"].object_list), 6)
        self.assertContains(response, 'aria-current="page"')
        self.assertContains(
            response,
            "?search=Public&amp;category=WORKSHOP&amp;page=2",
        )

        invalid_page = self.client.get(
            reverse("event_list"),
            {"page": "not-a-number"},
        )
        self.assertEqual(invalid_page.context["page_obj"].number, 1)

        last_page = self.client.get(reverse("event_list"), {"page": "999"})
        self.assertEqual(last_page.context["page_obj"].number, 3)

    def test_cancelled_events_are_not_publicly_listed(self):
        organizer = make_organizer()
        event = make_event(organizer, title="Cancelled public event")
        cancel_event(organizer, event.pk)

        response = self.client.get(reverse("event_list"))

        self.assertNotContains(response, event.title)

    def test_category_filter_filters_events(self):
        organizer = make_organizer()
        seminar = make_event(
            organizer,
            title="Research Seminar",
            category=Event.Category.SEMINAR,
        )
        workshop = make_event(
            organizer,
            title="Design Workshop",
            category=Event.Category.WORKSHOP,
        )
        self.client.force_login(make_student())

        response = self.client.get(
            reverse("event_list"),
            {"category": Event.Category.SEMINAR},
        )

        self.assertContains(response, seminar.title)
        self.assertNotContains(response, workshop.title)

    def test_cancelled_event_is_not_in_the_list(self):
        organizer = make_organizer()
        event = make_event(organizer, title="Cancelled event")
        cancel_event(organizer, event.pk)
        self.client.force_login(make_student())

        response = self.client.get(reverse("event_list"))

        self.assertNotContains(response, event.title)

    def test_my_events_displays_waitlist_status(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        register_for_event(make_student(), event.pk)
        student = make_student()
        register_for_event(student, event.pk)
        self.client.force_login(student)

        response = self.client.get(reverse("my_events"))

        self.assertContains(response, "لیست انتظار #1")

    def test_student_gets_403_on_create_event(self):
        self.client.force_login(make_student())

        response = self.client.get(reverse("create_event"))

        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "دسترسی غیرمجاز", status_code=403)

    def test_organizer_cannot_open_another_organizers_edit_or_attendees_pages(self):
        owner = make_organizer()
        event = make_event(owner)
        self.client.force_login(make_organizer())

        edit_response = self.client.get(
            reverse("edit_event", kwargs={"event_id": event.pk}),
        )
        attendees_response = self.client.get(
            reverse("event_attendees", kwargs={"event_id": event.pk}),
        )

        self.assertEqual(edit_response.status_code, 403)
        self.assertEqual(attendees_response.status_code, 403)

    def test_organizer_can_create_and_edit_own_event(self):
        organizer = make_organizer()
        self.client.force_login(organizer)

        create_response = self.client.post(
            reverse("create_event"),
            valid_event_form_data(title="Created event"),
        )

        event = Event.objects.get(title="Created event")
        self.assertEqual(event.organizer, organizer)
        self.assertRedirects(
            create_response,
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )

        edit_response = self.client.post(
            reverse("edit_event", kwargs={"event_id": event.pk}),
            valid_event_form_data(title="Updated event", capacity="12"),
        )

        event.refresh_from_db()
        self.assertEqual(event.title, "Updated event")
        self.assertEqual(event.capacity, 12)
        self.assertRedirects(
            edit_response,
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )

    def test_reducing_capacity_below_confirmed_shows_error_without_saving(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=4)
        register_for_event(make_student(), event.pk)
        register_for_event(make_student(), event.pk)
        self.client.force_login(organizer)
        form_data = valid_event_form_data(
            title=event.title,
            capacity="1",
        )

        response = self.client.post(
            reverse("edit_event", kwargs={"event_id": event.pk}),
            form_data,
        )

        event.refresh_from_db()
        self.assertContains(
            response,
            "ظرفیت نمی‌تواند از تعداد ثبت‌نام‌های تأییدشده کمتر باشد.",
        )
        self.assertEqual(event.capacity, 4)
        self.assertEqual(
            Registration.objects.filter(
                event=event,
                status=Registration.Status.CONFIRMED,
            ).count(),
            2,
        )

    def test_cancelling_event_hides_it_but_keeps_student_registration_cancelled(self):
        organizer = make_organizer()
        student = make_student()
        event = make_event(organizer, title="Cancelled organizer event")
        register_for_event(student, event.pk)
        self.client.force_login(organizer)

        cancel_response = self.client.post(
            reverse("cancel_event", kwargs={"event_id": event.pk}),
        )

        self.assertRedirects(cancel_response, reverse("my_events"))
        self.client.force_login(student)
        event_list_response = self.client.get(reverse("event_list"))
        my_events_response = self.client.get(reverse("my_events"))

        self.assertNotContains(event_list_response, event.title)
        self.assertContains(my_events_response, event.title)
        self.assertContains(my_events_response, "رویداد لغوشده")

    def test_organizer_my_events_shows_registration_counts_and_cancelled_badge(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        register_for_event(make_student(), event.pk)
        register_for_event(make_student(), event.pk)
        cancel_event(organizer, event.pk)
        self.client.force_login(organizer)

        response = self.client.get(reverse("my_events"))

        self.assertContains(response, "<bdi dir=\"ltr\">1 / 1</bdi> تأییدشده")
        self.assertContains(response, "<bdi dir=\"ltr\">1</bdi> در لیست انتظار")
        self.assertContains(response, "لغوشده")

    def test_attendees_page_displays_waitlist_in_order_with_positions(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        register_for_event(make_student(), event.pk)
        first_waitlisted = make_student()
        second_waitlisted = make_student()
        register_for_event(first_waitlisted, event.pk)
        register_for_event(second_waitlisted, event.pk)
        self.client.force_login(organizer)

        response = self.client.get(
            reverse("event_attendees", kwargs={"event_id": event.pk}),
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, event.title)
        self.assertLess(
            response.content.index(first_waitlisted.username.encode()),
            response.content.index(second_waitlisted.username.encode()),
        )
        self.assertContains(response, '<th scope="row">2</th>', html=True)

    def test_event_detail_prepares_capacity_and_role_specific_controls(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=3)
        student = make_student()
        register_for_event(student, event.pk)

        self.client.force_login(student)
        student_response = self.client.get(
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )
        self.assertContains(student_response, "ظرفیت باقی‌مانده")
        self.assertContains(
            student_response,
            '<strong class="registration-capacity__remaining"><bdi dir="ltr">2</bdi> جای خالی</strong>',
            html=True,
        )
        self.assertContains(student_response, "وضعیت ثبت‌نام")
        self.assertNotContains(student_response, ">شرکت‌کنندگان</a>")

        self.client.force_login(organizer)
        organizer_response = self.client.get(
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )
        self.assertContains(organizer_response, "ظرفیت باقی‌مانده")
        self.assertContains(organizer_response, ">ویرایش</a>")
        self.assertContains(organizer_response, ">شرکت‌کنندگان</a>")
        self.assertNotContains(organizer_response, "وضعیت ثبت‌نام")

        self.client.force_login(make_organizer())
        other_organizer_response = self.client.get(
            reverse("event_detail", kwargs={"event_id": event.pk}),
        )
        self.assertNotContains(other_organizer_response, ">ویرایش</a>")
        self.assertNotContains(other_organizer_response, ">شرکت‌کنندگان</a>")

    def test_organizer_events_are_ordered_by_start_time_descending(self):
        organizer = make_organizer()
        earlier = make_event(
            organizer,
            title="Earlier event",
            start_time=timezone.now() + timedelta(days=3),
            end_time=timezone.now() + timedelta(days=3, hours=1),
        )
        later = make_event(
            organizer,
            title="Later event",
            start_time=timezone.now() + timedelta(days=5),
            end_time=timezone.now() + timedelta(days=5, hours=1),
        )
        self.client.force_login(organizer)

        response = self.client.get(reverse("my_events"))

        self.assertLess(
            response.content.index(later.title.encode()),
            response.content.index(earlier.title.encode()),
        )
