from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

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
