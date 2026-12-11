"""Tests for US8: a student sees the status of their own applications."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, ClubMembership, Event, User


class MyApplicationsPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            "manager", password="pass12345", role=User.Role.SYSTEM_MANAGER
        )
        cls.lead = User.objects.create_user(
            "lead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.other_student = User.objects.create_user("other", password="pass12345")
        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)
        ClubMembership.objects.create(
            club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD
        )
        start = timezone.now() + timedelta(days=7)

        def make_event(title, days):
            at = start + timedelta(days=days)
            return Event.objects.create(
                club=cls.club,
                title=title,
                start_at=at,
                end_at=at + timedelta(hours=2),
                capacity=10,
                status=Event.Status.PUBLISHED,
                created_by=cls.manager,
            )

        cls.pending_event = make_event("Django Workshop", 0)
        cls.approved_event = make_event("Hackathon Night", 1)
        cls.rejected_event = make_event("Chess Tournament", 2)
        cls.foreign_event = make_event("Secret Meetup", 3)

        Application.objects.create(event=cls.pending_event, student=cls.student)
        Application.objects.create(
            event=cls.approved_event,
            student=cls.student,
            status=Application.Status.APPROVED,
        )
        Application.objects.create(
            event=cls.rejected_event,
            student=cls.student,
            status=Application.Status.REJECTED,
            rejection_reason="Event is for seniors only",
        )
        Application.objects.create(
            event=cls.foreign_event,
            student=cls.other_student,
            status=Application.Status.APPROVED,
        )

    url = reverse("events:student_application_list")

    def test_lists_event_name_date_and_status_for_each_application(self):
        self.client.force_login(self.student)
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        for event in (self.pending_event, self.approved_event, self.rejected_event):
            self.assertContains(response, event.title)
            local = timezone.localtime(event.start_at)
            self.assertContains(response, local.strftime("%d %b %Y, %H:%M"))
        self.assertContains(response, "Pending")
        self.assertContains(response, "Approved")
        self.assertContains(response, "Rejected")
        self.assertContains(response, "Reason: Event is for seniors only")

    def test_only_the_logged_in_students_own_applications_are_shown(self):
        self.client.force_login(self.student)
        response = self.client.get(self.url)

        self.assertNotContains(response, self.foreign_event.title)
        self.assertEqual(
            {a.student_id for a in response.context["applications"]},
            {self.student.pk},
        )
        self.assertEqual(len(response.context["applications"]), 3)

    def test_status_updates_after_club_lead_review(self):
        application = Application.objects.get(
            event=self.pending_event, student=self.student
        )
        self.client.force_login(self.lead)
        self.client.post(
            reverse(
                "events:lead_application_review",
                args=[self.pending_event.pk, application.pk],
            ),
            {"status": Application.Status.APPROVED},
        )
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.APPROVED)

        self.client.force_login(self.student)
        response = self.client.get(self.url)
        row = next(
            a for a in response.context["applications"] if a.pk == application.pk
        )
        self.assertEqual(row.status, Application.Status.APPROVED)

    def test_empty_state_for_student_without_applications(self):
        newcomer = User.objects.create_user("newcomer", password="pass12345")
        self.client.force_login(newcomer)
        response = self.client.get(self.url)
        self.assertContains(response, "You have not applied to any events yet.")

    def test_anonymous_user_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_club_lead_cannot_open_student_applications_page(self):
        self.client.force_login(self.lead)
        self.assertEqual(self.client.get(self.url).status_code, 403)
