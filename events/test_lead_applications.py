"""Tests for club-lead application review and capacity enforcement."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, ClubMembership, Event, Notification, User


class LeadApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("manager", password="pass12345")
        cls.lead = User.objects.create_user(
            "lead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.other_lead = User.objects.create_user(
            "otherlead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.student2 = User.objects.create_user("student2", password="pass12345")
        cls.other_student = User.objects.create_user("otherstudent", password="pass12345")

        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)
        cls.other_club = Club.objects.create(name="Chess Club", created_by=cls.manager)
        ClubMembership.objects.create(
            club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD
        )
        ClubMembership.objects.create(
            club=cls.other_club, user=cls.other_lead, role=ClubMembership.Role.LEAD
        )

        start_at = timezone.now() + timedelta(days=5)
        cls.event = Event.objects.create(
            club=cls.club,
            title="Django Workshop",
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
            capacity=1,
            status=Event.Status.PUBLISHED,
            created_by=cls.lead,
        )
        cls.other_event = Event.objects.create(
            club=cls.other_club,
            title="Chess Workshop",
            start_at=start_at,
            end_at=start_at + timedelta(hours=2),
            capacity=5,
            status=Event.Status.PUBLISHED,
            created_by=cls.other_lead,
        )
        cls.application = Application.objects.create(event=cls.event, student=cls.student)
        cls.second_application = Application.objects.create(event=cls.event, student=cls.student2)
        cls.other_application = Application.objects.create(
            event=cls.other_event, student=cls.other_student
        )

    def list_url(self, event=None):
        return reverse("events:lead_application_list", args=[(event or self.event).pk])

    def review_url(self, application=None, event=None):
        application = application or self.application
        event = event or application.event
        return reverse(
            "events:lead_application_review", args=[event.pk, application.pk]
        )

    def test_only_authenticated_club_leads_can_open_application_list(self):
        anonymous_response = self.client.get(self.list_url())
        self.assertEqual(anonymous_response.status_code, 302)

        self.client.force_login(self.student)
        self.assertEqual(self.client.get(self.list_url()).status_code, 403)

    def test_lead_sees_only_applications_for_their_event(self):
        self.client.force_login(self.lead)

        response = self.client.get(self.list_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Django Workshop")
        self.assertContains(response, "student")
        self.assertContains(response, "student2")
        self.assertNotContains(response, "otherstudent")
        self.assertEqual(self.client.get(self.list_url(self.other_event)).status_code, 404)

    def test_lead_can_approve_pending_application_and_student_is_notified(self):
        self.client.force_login(self.lead)

        response = self.client.post(self.review_url(), {"status": "approved"})

        self.assertRedirects(response, self.list_url())
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.APPROVED)
        self.assertEqual(self.application.reviewed_by, self.lead)
        self.assertEqual(self.event.approved_count, self.event.capacity)
        notification = Notification.objects.get(application=self.application)
        self.assertEqual(notification.recipient, self.student)
        self.assertIn("approved", notification.message)

    def test_lead_can_reject_with_an_optional_reason(self):
        self.client.force_login(self.lead)

        response = self.client.post(
            self.review_url(),
            {"status": "rejected", "rejection_reason": "The event is full."},
        )

        self.assertRedirects(response, self.list_url())
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.REJECTED)
        self.assertEqual(self.application.rejection_reason, "The event is full.")
        self.assertEqual(self.application.reviewed_by, self.lead)
        self.assertIn("The event is full.", Notification.objects.get(application=self.application).message)

    def test_rejection_reason_can_be_left_blank(self):
        self.client.force_login(self.lead)

        response = self.client.post(self.review_url(), {"status": "rejected"})

        self.assertRedirects(response, self.list_url())
        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.REJECTED)
        self.assertEqual(self.application.rejection_reason, "")

    def test_approval_does_not_keep_a_rejection_reason(self):
        self.client.force_login(self.lead)

        self.client.post(
            self.review_url(),
            {"status": "approved", "rejection_reason": "This should not be saved."},
        )

        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.APPROVED)
        self.assertEqual(self.application.rejection_reason, "")

    def test_approval_cannot_exceed_event_capacity(self):
        self.client.force_login(self.lead)
        Application.objects.filter(pk=self.application.pk).update(status=Application.Status.APPROVED)

        response = self.client.post(self.review_url(self.second_application), {"status": "approved"})

        self.assertRedirects(response, self.list_url())
        self.second_application.refresh_from_db()
        self.assertEqual(self.second_application.status, Application.Status.PENDING)
        self.assertEqual(self.event.approved_count, self.event.capacity)
        self.assertFalse(Notification.objects.filter(application=self.second_application).exists())

    def test_lead_cannot_change_applications_for_another_club(self):
        self.client.force_login(self.lead)

        response = self.client.post(
            self.review_url(self.other_application),
            {"status": "approved"},
        )

        self.assertEqual(response.status_code, 404)
        self.other_application.refresh_from_db()
        self.assertEqual(self.other_application.status, Application.Status.PENDING)

    def test_reviewed_application_cannot_be_changed_again(self):
        self.client.force_login(self.lead)
        Application.objects.filter(pk=self.application.pk).update(status=Application.Status.APPROVED)

        self.client.post(self.review_url(), {"status": "rejected", "rejection_reason": "Changed"})

        self.application.refresh_from_db()
        self.assertEqual(self.application.status, Application.Status.APPROVED)
        self.assertEqual(self.application.rejection_reason, "")
