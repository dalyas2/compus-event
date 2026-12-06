from datetime import timedelta
from uuid import uuid4

from django.utils import timezone

from accounts.models import User
from events.models import Event


def make_student():
    identifier = uuid4().hex
    return User.objects.create_user(
        username=f"student_{identifier}",
        email=f"student_{identifier}@example.com",
        password="test-password",
        role=User.Role.STUDENT,
    )


def make_organizer():
    identifier = uuid4().hex
    return User.objects.create_user(
        username=f"organizer_{identifier}",
        email=f"organizer_{identifier}@example.com",
        password="test-password",
        role=User.Role.ORGANIZER,
    )


def make_event(organizer, **overrides):
    start_time = timezone.now() + timedelta(days=2)
    event_data = {
        "title": f"Test event {uuid4().hex}",
        "description": "Test event description",
        "category": Event.Category.WORKSHOP,
        "start_time": start_time,
        "end_time": start_time + timedelta(hours=1),
        "location": "Campus",
        "capacity": 10,
        "organizer": organizer,
    }
    event_data.update(overrides)
    return Event.objects.create(**event_data)
