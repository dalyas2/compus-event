import os
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from accounts.models import User
from accounts.services import request_organizer_role, set_user_role
from events.models import Event, Registration
from events.services.attendance_service import save_feedback, set_attendance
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

    def add_arguments(self, parser):
        parser.add_argument(
            "--full",
            action="store_true",
            help="Also create a finished event with attendance and feedback, "
            "and a waiting organizer request.",
        )

    def handle(self, *args, **options):
        allow_demo = os.getenv("ALLOW_DEMO_DATA", "").strip().lower() in (
            "1",
            "true",
            "yes",
            "on",
        )
        if not settings.DEBUG and not allow_demo:
            raise CommandError(
                "seed_demo is disabled in production. "
                "Set ALLOW_DEMO_DATA=True only for an explicit demo environment."
            )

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
                    "title": "کارگاه کامل نمونه",
                    "description": "کارگاهی با یک جایگاه تأییدشده و فهرست انتظار.",
                    "category": Event.Category.WORKSHOP,
                    "start_time": now + timedelta(days=30),
                    "end_time": now + timedelta(days=30, hours=2),
                    "location": "ساختمان مهندسی",
                    "capacity": 1,
                },
                {
                    "title": "سمینار آزاد نمونه",
                    "description": "سمیناری با ظرفیت خالی فراوان.",
                    "category": Event.Category.SEMINAR,
                    "start_time": now + timedelta(days=45),
                    "end_time": now + timedelta(days=45, hours=2),
                    "location": "تالار سخنرانی الف",
                    "capacity": 80,
                },
                {
                    "title": "مسابقه لغوشده نمونه",
                    "description": "رویدادی لغوشده که ثبت‌نام دانشجو در آن حفظ شده است.",
                    "category": Event.Category.COMPETITION,
                    "start_time": now + timedelta(days=50),
                    "end_time": now + timedelta(days=50, hours=3),
                    "location": "مرکز دانشجویی",
                    "capacity": 30,
                },
                {
                    "title": "بازدید علمی آغازشده نمونه",
                    "description": "رویدادی که زمان شروع آن گذشته است.",
                    "category": Event.Category.SCIENTIFIC_VISIT,
                    "start_time": now + timedelta(days=60),
                    "end_time": now + timedelta(days=60, hours=4),
                    "location": "پردیس پژوهشی",
                    "capacity": 20,
                },
                {
                    "title": "گردهمایی ارتباطات دانشگاهی",
                    "description": "گردهمایی برای گسترش ارتباطات دانشگاهی.",
                    "category": Event.Category.OTHER,
                    "start_time": now + timedelta(days=75),
                    "end_time": now + timedelta(days=75, hours=2),
                    "location": "سرسرای اصلی",
                    "capacity": 60,
                },
                {
                    "title": "کارگاه طراحی نمونه",
                    "description": "کارگاهی عملی برای آشنایی با طراحی.",
                    "category": Event.Category.WORKSHOP,
                    "start_time": now + timedelta(days=90),
                    "end_time": now + timedelta(days=90, hours=2),
                    "location": "کارگاه طراحی",
                    "capacity": 25,
                },
                {
                    "title": "سمینار دانشجویی نمونه",
                    "description": "سمیناری با ارائه دانشجویان.",
                    "category": Event.Category.SEMINAR,
                    "start_time": now + timedelta(days=105),
                    "end_time": now + timedelta(days=105, hours=2),
                    "location": "تالار سخنرانی ب",
                    "capacity": 45,
                },
                {
                    "title": "مسابقه برنامه‌نویسی نمونه",
                    "description": "مسابقه‌ای برای سنجش مهارت برنامه‌نویسی.",
                    "category": Event.Category.COMPETITION,
                    "start_time": now + timedelta(days=120),
                    "end_time": now + timedelta(days=120, hours=5),
                    "location": "آزمایشگاه رایانه",
                    "capacity": 40,
                },
            )
            seeded_events = {
                event_data["title"]: self._ensure_event(organizer, event_data)
                for event_data in events
            }

            started_event = seeded_events["بازدید علمی آغازشده نمونه"]
            self._ensure_registration(student, started_event)
            update_event(
                organizer,
                started_event.pk,
                notify_registrants=False,
                start_time=now - timedelta(hours=1),
                end_time=now + timedelta(hours=2),
            )

            full_event = seeded_events["کارگاه کامل نمونه"]
            self._ensure_registration(student, full_event)
            self._ensure_registration(second_student, full_event)

            cancelled_event = seeded_events["مسابقه لغوشده نمونه"]
            self._ensure_registration(student, cancelled_event)
            if not cancelled_event.is_cancelled:
                cancel_event(organizer, cancelled_event.pk)

            if options["full"]:
                self._add_finished_event(organizer, (student, second_student))
                self._add_organizer_request()

        self.stdout.write("Demo accounts (password for all: {}):".format(DEMO_PASSWORD))
        role_names = {
            User.Role.ADMIN: "Admin",
            User.Role.ORGANIZER: "Organizer",
            User.Role.STUDENT: "Student",
        }
        for username, _email, role in DEMO_ACCOUNTS:
            self.stdout.write("  {} ({})".format(username, role_names[role]))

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
                "A demo event title is already used by another organizer."
            )
        if event.is_cancelled:
            return event
        return update_event(
            organizer,
            event.pk,
            notify_registrants=False,
            **event_data,
        )

    def _add_finished_event(self, organizer, students):
        """Create one past event once, using the services in their real order."""
        title = "نشست آشنایی با پژوهش"
        if Event.objects.filter(title=title).exists():
            return
        now = timezone.now()
        event = create_event(
            organizer,
            title=title,
            description="گفت‌وگو با پژوهشگران درباره انتخاب موضوع و نوشتن مقاله.",
            category=Event.Category.SEMINAR,
            start_time=now + timedelta(days=1),
            end_time=now + timedelta(days=1, hours=2),
            location="کتابخانه مرکزی",
            capacity=30,
        )
        registrations = [register_for_event(user, event.pk) for user in students]
        update_event(
            organizer,
            event.pk,
            notify_registrants=False,
            start_time=now - timedelta(days=5, hours=2),
            end_time=now - timedelta(days=5),
        )
        set_attendance(organizer, registrations[1].ticket_code)
        save_feedback(
            students[1],
            event.pk,
            5,
            "مثال‌ها کاربردی بودند. کاش زمان پرسش و پاسخ بیشتر بود.",
        )

    def _add_organizer_request(self):
        username = "faculty_demo"
        if User.objects.filter(username=username).exists():
            return
        user = User.objects.create_user(
            username=username,
            email="faculty_demo@example.com",
            password=DEMO_PASSWORD,
        )
        request_organizer_role(user)

    def _ensure_registration(self, student, event):
        registration_exists = Registration.objects.filter(
            user=student,
            event=event,
        ).exists()
        if not registration_exists:
            register_for_event(student, event.pk)
