import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from django.db import connection
from django.test import TransactionTestCase

from accounts.models import User
from events.models import Registration
from events.services.registration_service import register_for_event
from events.tests.factories import make_event, make_organizer, make_student


class RegistrationConcurrencyTests(TransactionTestCase):
    @unittest.skipUnless(
        connection.vendor == "postgresql",
        "PostgreSQL is required because SQLite does not support row locks.",
    )
    def test_concurrent_registrations_respect_event_capacity(self):
        organizer = make_organizer()
        event = make_event(organizer, capacity=3)
        students = [make_student() for _ in range(10)]
        barrier = Barrier(len(students))

        def register_student(user_id):
            try:
                user = User.objects.get(pk=user_id)
                barrier.wait(timeout=30)
                return register_for_event(user, event.pk).status
            finally:
                connection.close()

        with ThreadPoolExecutor(max_workers=len(students)) as executor:
            statuses = list(
                executor.map(
                    register_student,
                    [student.pk for student in students],
                )
            )

        self.assertEqual(
            statuses.count(Registration.Status.CONFIRMED),
            3,
        )
        self.assertEqual(
            statuses.count(Registration.Status.WAITLISTED),
            7,
        )
        self.assertEqual(
            Registration.objects.filter(
                event=event,
                status=Registration.Status.CONFIRMED,
            ).count(),
            3,
        )
