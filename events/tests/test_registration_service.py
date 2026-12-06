from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from events.models import Event, Registration
from events.services.event_service import cancel_event
from events.services.exceptions import (
    AlreadyRegisteredError,
    EventStartedError,
)
from events.services.queries import (
    get_student_registrations,
    list_upcoming_events,
)
from events.services.registration_service import (
    cancel_registration,
    get_registration_state,
    register_for_event,
)
from events.tests.factories import make_event, make_organizer, make_student


class RegistrationServiceTests(TestCase):
    def test_r1_confirmed_never_exceeds_capacity(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=2)
        students = [make_student() for _ in range(5)]

        registrations = [
            register_for_event(student, event.pk)
            for student in students
        ]

        self.assertEqual(
            Registration.objects.filter(
                event=event,
                status=Registration.Status.CONFIRMED,
            ).count(),
            event.capacity,
        )
        self.assertLessEqual(
            sum(
                registration.status == Registration.Status.CONFIRMED
                for registration in registrations
            ),
            event.capacity,
        )

    def test_r2_full_event_puts_new_registration_at_end_of_waitlist(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        students = [make_student() for _ in range(3)]

        for student in students:
            register_for_event(student, event.pk)

        waitlisted = list(
            Registration.objects.filter(
                event=event,
                status=Registration.Status.WAITLISTED,
            ).order_by("created_at", "id")
        )
        self.assertEqual(
            [registration.user_id for registration in waitlisted],
            [students[1].pk, students[2].pk],
        )

    def test_r3_cancel_confirmed_promotes_first_waitlisted(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        students = [make_student() for _ in range(3)]
        registrations = [
            register_for_event(student, event.pk)
            for student in students
        ]

        cancel_registration(students[0], event.pk)

        registrations[1].refresh_from_db()
        registrations[2].refresh_from_db()
        self.assertEqual(
            registrations[1].status,
            Registration.Status.CONFIRMED,
        )
        self.assertEqual(
            registrations[2].status,
            Registration.Status.WAITLISTED,
        )

    def test_r3_cancelling_waitlisted_does_not_promote_anyone(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        students = [make_student() for _ in range(3)]
        registrations = [
            register_for_event(student, event.pk)
            for student in students
        ]

        cancel_registration(students[1], event.pk)

        registrations[0].refresh_from_db()
        registrations[2].refresh_from_db()
        self.assertEqual(
            registrations[0].status,
            Registration.Status.CONFIRMED,
        )
        self.assertEqual(
            registrations[2].status,
            Registration.Status.WAITLISTED,
        )
        self.assertFalse(
            Registration.objects.filter(pk=registrations[1].pk).exists()
        )

    def test_r4_duplicate_registration_rejected(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        confirmed_student = make_student()
        waitlisted_student = make_student()

        confirmed = register_for_event(confirmed_student, event.pk)
        waitlisted = register_for_event(waitlisted_student, event.pk)

        self.assertEqual(confirmed.status, Registration.Status.CONFIRMED)
        self.assertEqual(waitlisted.status, Registration.Status.WAITLISTED)
        for student in (confirmed_student, waitlisted_student):
            with self.subTest(status=student.registrations.get().status):
                with self.assertRaises(AlreadyRegisteredError):
                    register_for_event(student, event.pk)

    def test_r5_cannot_register_or_cancel_after_start(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=2)
        registered_student = make_student()
        other_student = make_student()
        register_for_event(registered_student, event.pk)

        event.start_time = timezone.now() - timedelta(minutes=1)
        event.save(update_fields=("start_time",))

        with self.assertRaises(EventStartedError):
            register_for_event(other_student, event.pk)
        with self.assertRaises(EventStartedError):
            cancel_registration(registered_student, event.pk)

    def test_r7_cancelled_event_hidden_from_list_but_in_student_registrations_as_cancelled(self):
        organizer = make_organizer()
        student = make_student()
        event = make_event(organizer)
        registration = register_for_event(student, event.pk)

        cancel_event(organizer, event.pk)

        self.assertFalse(list_upcoming_events().filter(pk=event.pk).exists())
        student_registrations = get_student_registrations(student)
        saved_registration = student_registrations.get(pk=registration.pk)
        self.assertTrue(saved_registration.event.is_cancelled)
        self.assertEqual(
            get_registration_state(student, saved_registration.event).state,
            "EVENT_CANCELLED",
        )

    def test_get_registration_state_returns_waitlist_position(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=1)
        students = [make_student() for _ in range(3)]

        for student in students:
            register_for_event(student, event.pk)

        self.assertEqual(
            get_registration_state(students[1], event).waitlist_position,
            1,
        )
        self.assertEqual(
            get_registration_state(students[2], event).waitlist_position,
            2,
        )
