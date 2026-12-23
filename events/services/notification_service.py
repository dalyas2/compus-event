import logging

from django.conf import settings
from django.core.mail import EmailMessage, get_connection
from django.db import transaction

from events.models import Notification

logger = logging.getLogger(__name__)


def notify(users, kind, title, body="", event=None):
    """Store an in-app notification per user and optionally email it after commit."""
    recipients = list(users)
    Notification.objects.bulk_create(
        Notification(
            user=user,
            kind=kind,
            title=title[:255],
            body=body,
            event=event,
        )
        for user in recipients
    )
    addresses = [user.email for user in recipients if user.email]
    if settings.NOTIFY_BY_EMAIL and addresses:
        transaction.on_commit(lambda: _send_emails(addresses, title, body))
    return len(recipients)


def _send_emails(addresses, title, body):
    """Email each person separately; a mail failure must never undo the operation."""
    subject = " ".join(title.split())
    try:
        with get_connection() as connection:
            for address in addresses:
                EmailMessage(
                    subject,
                    body or title,
                    to=[address],
                    connection=connection,
                ).send()
    except Exception:
        logger.exception("Could not send notification emails.")


def unread_count(user):
    return Notification.objects.filter(user=user, is_read=False).count()


def list_notifications(user):
    return Notification.objects.filter(user=user).select_related("event")


def mark_all_read(user):
    return Notification.objects.filter(user=user, is_read=False).update(is_read=True)
