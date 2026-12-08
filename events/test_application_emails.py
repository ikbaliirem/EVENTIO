"""US9: e-mail when an application is approved or rejected."""

from datetime import timedelta
from smtplib import SMTPException
from unittest import mock

from django.conf import settings
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, ClubMembership, Event, User


class DecisionEmailTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("manager", password="pass12345")
        cls.lead = User.objects.create_user(
            "lead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.other_lead = User.objects.create_user(
            "otherlead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.student = User.objects.create_user(
            "student",
            password="pass12345",
            email="student@ostimteknik.edu.tr",
            first_name="Zeynep",
            last_name="Demir",
        )
        cls.student2 = User.objects.create_user(
            "student2", password="pass12345", email="student2@ostimteknik.edu.tr"
        )
        cls.no_mail_student = User.objects.create_user("nomail", password="pass12345")

        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)
        other_club = Club.objects.create(name="Chess Club", created_by=cls.manager)
        ClubMembership.objects.create(club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD)
        ClubMembership.objects.create(
            club=other_club, user=cls.other_lead, role=ClubMembership.Role.LEAD
        )

        start_at = timezone.now() + timedelta(days=5)
        cls.event = Event.objects.create(
            club=cls.club,
            title="Django Workshop",
            location="Lab B-204",
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
            capacity=1,
            status=Event.Status.PUBLISHED,
            created_by=cls.lead,
        )

    def setUp(self):
        self.application = Application.objects.create(event=self.event, student=self.student)

    def review(self, application, status, reason="", user=None):
        self.client.force_login(user or self.lead)
        url = reverse(
            "events:lead_application_review",
            kwargs={"event_pk": application.event_id, "application_pk": application.pk},
        )
        with self.captureOnCommitCallbacks(execute=True):
            return self.client.post(url, {"status": status, "rejection_reason": reason})

    # ---- e-mail is sent -------------------------------------------------

    def test_approval_sends_email(self):
        self.review(self.application, Application.Status.APPROVED)

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["student@ostimteknik.edu.tr"])
        self.assertEqual(message.from_email, settings.DEFAULT_FROM_EMAIL)
        self.assertIn("Approved", message.subject)
        self.assertIn("Django Workshop", message.subject)
        self.assertIn("Hello Zeynep Demir", message.body)
        self.assertIn("has been approved", message.body)
        self.assertIn("Software Club", message.body)
        self.assertIn("Lab B-204", message.body)
        self.assertIn("http://testserver/events/", message.body)

    def test_rejection_sends_email_with_reason(self):
        self.review(self.application, Application.Status.REJECTED, reason="Event is for members")

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertIn("Application update", message.subject)
        self.assertIn("was not approved", message.body)
        self.assertIn("Reason: Event is for members", message.body)

    def test_rejection_without_reason(self):
        self.review(self.application, Application.Status.REJECTED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("Reason:", mail.outbox[0].body)

    def test_each_decision_sends_its_own_email(self):
        second = Application.objects.create(event=self.event, student=self.student2)
        self.review(self.application, Application.Status.APPROVED)
        self.review(second, Application.Status.REJECTED)
        self.assertEqual(
            [m.to for m in mail.outbox],
            [["student@ostimteknik.edu.tr"], ["student2@ostimteknik.edu.tr"]],
        )

    # ---- no e-mail when nothing changed ---------------------------------

    def test_no_email_when_event_is_full(self):
        Application.objects.create(
            event=self.event, student=self.student2, status=Application.Status.APPROVED
        )
        self.review(self.application, Application.Status.APPROVED)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.PENDING)
        self.assertEqual(len(mail.outbox), 0)

    def test_no_email_when_already_reviewed(self):
        self.review(self.application, Application.Status.APPROVED)
        mail.outbox.clear()
        self.review(self.application, Application.Status.REJECTED)
        self.assertEqual(len(mail.outbox), 0)

    def test_no_email_for_other_clubs_lead(self):
        response = self.review(self.application, Application.Status.APPROVED, user=self.other_lead)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(len(mail.outbox), 0)

    # ---- the decision is never blocked by e-mail problems ----------------

    def test_student_without_email_still_gets_decision(self):
        application = Application.objects.create(event=self.event, student=self.no_mail_student)
        with self.assertLogs("events.emails", level="WARNING"):
            self.review(application, Application.Status.REJECTED)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.REJECTED)
        self.assertEqual(len(mail.outbox), 0)

    def test_mail_server_error_does_not_break_review(self):
        with mock.patch(
            "events.emails.EmailMessage.send", side_effect=SMTPException("server down")
        ):
            with self.assertLogs("events.emails", level="ERROR"):
                response = self.review(self.application, Application.Status.APPROVED)
        self.assertEqual(response.status_code, 302)
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.APPROVED)

    # ---- decisions from the admin panel ---------------------------------

    def admin_change(self, **changes):
        admin = User.objects.create_superuser("admin", "admin@example.test", "pass12345")
        self.client.force_login(admin)
        data = {
            "event": self.application.event_id,
            "student": self.application.student_id,
            "status": self.application.status,
            "rejection_reason": self.application.rejection_reason,
            "reviewed_by": "",
        }
        data.update(changes)
        url = reverse("admin:events_application_change", args=[self.application.pk])
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)

    def test_admin_status_change_sends_email(self):
        self.admin_change(status=Application.Status.APPROVED)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("Approved", mail.outbox[0].subject)

    def test_admin_edit_without_status_change_sends_nothing(self):
        self.admin_change(rejection_reason="note only")
        self.assertEqual(len(mail.outbox), 0)
