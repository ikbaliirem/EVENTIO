"""E-mails sent to students. US9: e-mail when an application is approved or rejected.

Which backend delivers the mail comes from settings (``MAILERS``):
the console backend prints it to the terminal / Render logs, so no real
e-mail account or password is needed for the demo.
"""

import logging

from django.core.mail import EmailMessage
from django.utils import timezone

from .models import Application

logger = logging.getLogger(__name__)

DECISION_STATUSES = (Application.Status.APPROVED, Application.Status.REJECTED)


def build_decision_email(application, events_url=None):
    """Return (subject, body) for an approved or rejected application."""
    event = application.event
    student = application.student
    name = student.get_full_name() or student.username
    start = timezone.localtime(event.start_at).strftime("%d %B %Y, %H:%M")

    if application.status == Application.Status.APPROVED:
        subject = f"Approved: {event.title}"
        decision = (
            f'Good news! Your application for "{event.title}" has been approved.\n'
            "We look forward to seeing you there."
        )
    else:
        subject = f"Application update: {event.title}"
        decision = f'Unfortunately, your application for "{event.title}" was not approved.'
        if application.rejection_reason:
            decision += f"\nReason: {application.rejection_reason}"

    lines = [
        f"Hello {name},",
        "",
        decision,
        "",
        "Event details",
        f"  Club:     {event.club.name}",
        f"  Date:     {start}",
    ]
    if event.location:
        lines.append(f"  Location: {event.location}")
    if events_url:
        lines += ["", f"See all events: {events_url}"]
    lines += ["", "- Eventio"]
    return subject, "\n".join(lines)


def send_application_decision_email(application, events_url=None):
    """E-mail the student about an approved/rejected application.

    Returns True when the mail was handed to the backend. Never raises:
    a mail problem must not undo or break the club lead's decision.
    """
    if application.status not in DECISION_STATUSES:
        return False

    recipient = (application.student.email or "").strip()
    if not recipient:
        logger.warning(
            "No e-mail sent for application %s: student %s has no e-mail address.",
            application.pk,
            application.student.username,
        )
        return False

    subject, body = build_decision_email(application, events_url)
    try:
        EmailMessage(subject=subject, body=body, to=[recipient]).send()
    except Exception:
        logger.exception("Could not send decision e-mail for application %s.", application.pk)
        return False
    return True
