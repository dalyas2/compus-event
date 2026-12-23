import uuid

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("events", "0005_fill_ticket_codes"),
    ]

    operations = [
        migrations.AlterField(
            model_name="registration",
            name="ticket_code",
            field=models.UUIDField(
                default=uuid.uuid4,
                editable=False,
                unique=True,
                verbose_name="کد بلیت",
            ),
        ),
    ]
