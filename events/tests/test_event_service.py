from datetime import timedelta

from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from events.models import Registration
from events.services.event_service import (
    create_event,
    update_event,
    cancel_event,
)
from events.services.exceptions import (
    CapacityBelowConfirmedError,
    InvalidEventDataError,
    PermissionDeniedError,
)
from events.services.registration_service import register_for_event
from events.tests.factories import make_event, make_organizer, make_student


class EventServiceTests(TestCase):
    def test_separate_django_admin_is_not_exposed_for_registrations(self):
        admin_user = User.objects.create_superuser(
            username="registration_admin",
            email="registration-admin@example.com",
            password="test-password",
        )
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        student = make_student()
        registration = register_for_event(student, event.pk)
        self.client.force_login(admin_user)

        response = self.client.get("/admin/")

        self.assertRedirects(response, "/management/")
        self.assertTrue(Registration.objects.filter(pk=registration.pk).exists())

    def test_separate_django_admin_event_change_route_is_not_exposed(self):
        admin_user = User.objects.create_superuser(
            username="event_admin",
            email="event-admin@example.com",
            password="test-password",
        )
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        student = make_student()
        register_for_event(student, event.pk)
        waiter = make_student()
        register_for_event(waiter, event.pk)

        self.client.force_login(admin_user)
        response = self.client.post(
            "/admin/events/event/{}/change/".format(event.pk),
            {
                "title": event.title,
                "capacity": 3,
                "start_time": event.start_time,
                "end_time": event.end_time,
                "category": event.category,
                "location": event.location,
                "organizer": organizer.pk,
                "description": event.description,
            },
        )

        event.refresh_from_db()
        waiter_registration = Registration.objects.get(user=waiter, event=event)
        self.assertEqual(event.capacity, 1)
        self.assertEqual(
            waiter_registration.status,
            Registration.Status.WAITLISTED,
        )
        self.assertEqual(response.status_code, 404)

    def test_invalid_registration_status_rejected_by_database(self):
        organizer = make_organizer()
        event = make_event(organizer)
        student = make_student()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Registration.objects.create(
                    user=student,
                    event=event,
                    status="INVALID",
                )

    def test_r6_cannot_reduce_capacity_below_confirmed(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=4)
        students = [make_student() for _ in range(3)]
        for student in students:
            register_for_event(student, event.pk)

        with self.assertRaises(CapacityBelowConfirmedError):
            update_event(organizer, event.pk, capacity=2)

        updated_event = update_event(organizer, event.pk, capacity=3)
        self.assertEqual(updated_event.capacity, 3)

    def test_organizer_cannot_edit_or_cancel_another_organizers_event(self):
        owner = make_organizer()
        other_organizer = make_organizer()
        event = make_event(owner)
        original_title = event.title

        with self.assertRaises(PermissionDeniedError):
            update_event(other_organizer, event.pk, title="Unauthorized edit")
        with self.assertRaises(PermissionDeniedError):
            cancel_event(other_organizer, event.pk)

        event.refresh_from_db()
        self.assertEqual(event.title, original_title)
        self.assertFalse(event.is_cancelled)

    def test_student_cannot_create_events(self):
        student = make_student()
        start_time = timezone.now() + timedelta(days=2)
        event_data = {
            "title": "Unauthorized event",
            "description": "Not allowed",
            "category": "WORKSHOP",
            "start_time": start_time,
            "end_time": start_time + timedelta(hours=1),
            "location": "Campus",
            "capacity": 10,
        }

        with self.assertRaises(PermissionDeniedError):
            create_event(student, **event_data)

    def test_increasing_capacity_promotes_waitlisted_users(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        students = [make_student() for _ in range(3)]
        registrations = [
            register_for_event(student, event.pk)
            for student in students
        ]

        update_event(organizer, event.pk, capacity=3)

        for registration in registrations:
            registration.refresh_from_db()
            self.assertEqual(
                registration.status,
                Registration.Status.CONFIRMED,
            )

    def test_update_rejects_end_time_before_start_time(self):
        organizer = make_organizer()
        event = make_event(organizer)
        original_start = event.start_time

        with self.assertRaises(InvalidEventDataError):
            update_event(
                organizer,
                event.pk,
                start_time=event.end_time + timedelta(hours=1),
            )

        event.refresh_from_db()
        self.assertEqual(event.start_time, original_start)
