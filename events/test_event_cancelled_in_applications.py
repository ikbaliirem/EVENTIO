"""Tests for US15: "Event cancelled" is shown in My applications."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, ClubMembership, Event, User


class EventCancelledInMyApplicationsTests(TestCase):
    url = reverse("events:student_application_list")

    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            "manager", password="pass12345", role=User.Role.SYSTEM_MANAGER
        )
        cls.lead = User.objects.create_user(
            "lead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)
        ClubMembership.objects.create(
            club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD
        )

    def make_event(self, title):
        start = timezone.now() + timedelta(days=5)
        return Event.objects.create(
            club=self.club,
            title=title,
            start_at=start,
            end_at=start + timedelta(hours=2),
            capacity=10,
            status=Event.Status.PUBLISHED,
            created_by=self.manager,
        )

    def test_cancelled_event_shows_event_cancelled_instead_of_status(self):
        for status in (Application.Status.APPROVED, Application.Status.PENDING):
            with self.subTest(status=status):
                event = self.make_event(f"Workshop {status}")
                Application.objects.create(event=event, student=self.student, status=status)
                event.status = Event.Status.CANCELLED
                event.save()

                self.client.force_login(self.student)
                response = self.client.get(self.url)

                self.assertContains(response, "Event cancelled")
                row = response.content.decode().split(event.title, 1)[1].split("</tr>", 1)[0]
                self.assertNotIn(Application.Status(status).label, row)
                self.assertNotIn("Cancel application", row)

    def test_active_event_still_shows_status_and_cancel_button(self):
        event = self.make_event("Hackathon")
        Application.objects.create(
            event=event, student=self.student, status=Application.Status.APPROVED
        )
        self.client.force_login(self.student)
        response = self.client.get(self.url)

        self.assertNotContains(response, "Event cancelled")
        self.assertContains(response, "Approved")
        self.assertContains(response, "Cancel application")

    def test_lead_cancelling_event_updates_student_page(self):
        event = self.make_event("Chess Night")
        Application.objects.create(
            event=event, student=self.student, status=Application.Status.APPROVED
        )
        self.client.force_login(self.lead)
        self.client.post(reverse("events:lead_event_delete", args=[event.pk]))
        event.refresh_from_db()
        self.assertEqual(event.status, Event.Status.CANCELLED)

        self.client.force_login(self.student)
        response = self.client.get(self.url)
        self.assertContains(response, "Event cancelled")
        self.assertNotContains(response, "Cancel application")

    def test_cannot_cancel_application_for_cancelled_event_by_direct_post(self):
        event = self.make_event("Robotics Day")
        application = Application.objects.create(
            event=event, student=self.student, status=Application.Status.APPROVED
        )
        event.status = Event.Status.CANCELLED
        event.save()

        self.client.force_login(self.student)
        response = self.client.post(
            reverse("events:student_application_cancel", args=[application.pk]),
            follow=True,
        )

        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.APPROVED)
        self.assertContains(response, "This event was cancelled by the club")
