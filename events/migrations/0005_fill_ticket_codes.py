import uuid

from django.db import migrations


def fill_ticket_codes(apps, schema_editor):
    """Give every existing registration its own ticket before codes become unique."""
    Registration = apps.get_model("events", "Registration")
    for registration in Registration.objects.filter(ticket_code=None):
        registration.ticket_code = uuid.uuid4()
        registration.save(update_fields=("ticket_code",))


class Migration(migrations.Migration):

    dependencies = [
        ("events", "0004_event_experience"),
    ]

    operations = [
        migrations.RunPython(fill_ticket_codes, migrations.RunPython.noop),
    ]
