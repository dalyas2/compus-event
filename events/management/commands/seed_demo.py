from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.services import set_user_role
from events.models import Event, Registration
from events.services.event_service import cancel_event, create_event, update_event
from events.services.registration_service import register_for_event


DEMO_PASSWORD = "demo12345"
DEMO_ACCOUNTS = (
    ("admin_demo", "admin_demo@example.com", User.Role.ADMIN),
    ("organizer_demo", "organizer_demo@example.com", User.Role.ORGANIZER),
    ("student_demo", "student_demo@example.com", User.Role.STUDENT),
    ("student2_demo", "student2_demo@example.com", User.Role.STUDENT),
)


class Command(BaseCommand):
    help = "Create or refresh demo users, events, and registrations."

    def handle(self, *args, **options):
        with transaction.atomic():
            users = {
                username: self._ensure_user(username, email, role)
                for username, email, role in DEMO_ACCOUNTS
            }
            organizer = users["organizer_demo"]
            student = users["student_demo"]
            second_student = users["student2_demo"]

            now = timezone.now()
            events = (
                {
                    "title": "Demo: Full Workshop",
                    "description": "A workshop with one confirmed place and a waitlist.",
                    "category": Event.Category.WORKSHOP,
                    "start_time": now + timedelta(days=30),
                    "end_time": now + timedelta(days=30, hours=2),
                    "location": "Engineering Building",
                    "capacity": 1,
                },
                {
                    "title": "Demo: Open Seminar",
                    "description": "A seminar with plenty of available places.",
                    "category": Event.Category.SEMINAR,
                    "start_time": now + timedelta(days=45),
                    "end_time": now + timedelta(days=45, hours=2),
                    "location": "Lecture Hall A",
                    "capacity": 80,
                },
                {
                    "title": "Demo: Cancelled Competition",
                    "description": "Cancelled, while retaining its student registration.",
                    "category": Event.Category.COMPETITION,
                    "start_time": now + timedelta(days=50),
                    "end_time": now + timedelta(days=50, hours=3),
                    "location": "Student Center",
                    "capacity": 30,
                },
                {
                    "title": "Demo: Started Scientific Visit",
                    "description": "An event that has already started.",
                    "category": Event.Category.SCIENTIFIC_VISIT,
                    "start_time": now + timedelta(days=60),
                    "end_time": now + timedelta(days=60, hours=4),
                    "location": "Research Campus",
                    "capacity": 20,
                },
                {
                    "title": "Demo: Campus Networking",
                    "description": "A campus networking event.",
                    "category": Event.Category.OTHER,
                    "start_time": now + timedelta(days=75),
                    "end_time": now + timedelta(days=75, hours=2),
                    "location": "Main Atrium",
                    "capacity": 60,
                },
                {
                    "title": "Demo: Design Workshop",
                    "description": "A practical design workshop.",
                    "category": Event.Category.WORKSHOP,
                    "start_time": now + timedelta(days=90),
                    "end_time": now + timedelta(days=90, hours=2),
                    "location": "Design Studio",
                    "capacity": 25,
                },
                {
                    "title": "Demo: Student Seminar",
                    "description": "A student-led seminar.",
                    "category": Event.Category.SEMINAR,
                    "start_time": now + timedelta(days=105),
                    "end_time": now + timedelta(days=105, hours=2),
                    "location": "Lecture Hall B",
                    "capacity": 45,
                },
                {
                    "title": "Demo: Coding Competition",
                    "description": "An upcoming coding competition.",
                    "category": Event.Category.COMPETITION,
                    "start_time": now + timedelta(days=120),
                    "end_time": now + timedelta(days=120, hours=5),
                    "location": "Computing Lab",
                    "capacity": 40,
                },
            )
            seeded_events = {
                event_data["title"]: self._ensure_event(organizer, event_data)
                for event_data in events
            }

            started_event = seeded_events["Demo: Started Scientific Visit"]
            self._ensure_registration(student, started_event)
            update_event(
                organizer,
                started_event.pk,
                start_time=now - timedelta(hours=1),
                end_time=now + timedelta(hours=2),
            )

            full_event = seeded_events["Demo: Full Workshop"]
            self._ensure_registration(student, full_event)
            self._ensure_registration(second_student, full_event)

            cancelled_event = seeded_events["Demo: Cancelled Competition"]
            self._ensure_registration(student, cancelled_event)
            if not cancelled_event.is_cancelled:
                cancel_event(organizer, cancelled_event.pk)

        self.stdout.write("Demo accounts (password for all: {}):".format(DEMO_PASSWORD))
        for username, _email, role in DEMO_ACCOUNTS:
            self.stdout.write("  {} ({})".format(username, role.label))

    def _ensure_user(self, username, email, role):
        user = User.objects.filter(username=username).first()
        if user is None:
            if role == User.Role.ADMIN:
                user = User.objects.create_superuser(
                    username=username,
                    email=email,
                    password=DEMO_PASSWORD,
                )
            else:
                user = User.objects.create_user(
                    username=username,
                    email=email,
                    password=DEMO_PASSWORD,
                    role=role,
                )
        user = set_user_role(user, role)
        user.email = email
        user.is_active = True
        user.is_superuser = role == User.Role.ADMIN
        user.set_password(DEMO_PASSWORD)
        user.save(
            update_fields=(
                "email",
                "is_active",
                "is_superuser",
                "password",
            ),
        )
        return user

    def _ensure_event(self, organizer, event_data):
        event = Event.objects.filter(title=event_data["title"]).first()
        if event is None:
            return create_event(organizer, **event_data)
        if event.organizer_id != organizer.pk:
            raise CommandError(
                "A demo event title is already used by another organizer: "
                "{}".format(event.title)
            )
        if event.is_cancelled:
            return event
        return update_event(organizer, event.pk, **event_data)

    def _ensure_registration(self, student, event):
        registration_exists = Registration.objects.filter(
            user=student,
            event=event,
        ).exists()
        if not registration_exists:
            register_for_event(student, event.pk)
