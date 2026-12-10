"""Tests for student application cancellation (US14)."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, Event, User


class StudentApplicationCancellationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            "manager", password="pass12345", role=User.Role.SYSTEM_MANAGER
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.other_student = User.objects.create_user("other", password="pass12345")
        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)
        start = timezone.now() + timedelta(days=7)
        cls.event = Event.objects.create(
            club=cls.club,
            title="Django Workshop",
            description="Intro to Django",
            location="Room 204",
            start_at=start,
            end_at=start + timedelta(hours=2),
            capacity=1,
            status=Event.Status.PUBLISHED,
            created_by=cls.manager,
        )

    def cancel_url(self, application):
        return reverse("events:student_application_cancel", args=[application.pk])

    def test_pending_application_can_be_cancelled_and_student_can_reapply(self):
        application = Application.objects.create(event=self.event, student=self.student)
        self.client.force_login(self.student)

        events_page = self.client.get(reverse("events:student_event_list"))
        self.assertContains(events_page, "Cancel application")
        response = self.client.post(self.cancel_url(application), {"return_to": "events"})

        self.assertRedirects(response, reverse("events:student_event_list"))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.CANCELLED)
        self.assertContains(self.client.get(reverse("events:student_event_list")), ">Apply</button>")

        self.client.post(reverse("events:student_event_apply", args=[self.event.pk]))
        self.assertEqual(
            Application.objects.filter(event=self.event, student=self.student).count(), 2
        )
        self.assertEqual(
            Application.objects.filter(
                event=self.event,
                student=self.student,
                status=Application.Status.PENDING,
            ).count(),
            1,
        )

    def test_approved_application_can_be_cancelled_and_releases_capacity(self):
        application = Application.objects.create(
            event=self.event,
            student=self.student,
            status=Application.Status.APPROVED,
        )
        self.client.force_login(self.student)

        response = self.client.post(self.cancel_url(application), {"return_to": "applications"})

        self.assertRedirects(response, reverse("events:student_application_list"))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.CANCELLED)
        self.assertEqual(self.event.approved_count, 0)

        self.client.force_login(self.other_student)
        response = self.client.post(reverse("events:student_event_apply", args=[self.event.pk]))
        self.assertRedirects(response, reverse("events:student_event_list"))
        self.assertTrue(
            Application.objects.filter(
                event=self.event,
                student=self.other_student,
                status=Application.Status.PENDING,
            ).exists()
        )

    def test_approved_application_can_be_cancelled_from_my_applications(self):
        application = Application.objects.create(
            event=self.event,
            student=self.student,
            status=Application.Status.APPROVED,
        )
        self.client.force_login(self.student)

        page = self.client.get(reverse("events:student_application_list"))
        self.assertContains(page, "Approved")
        self.assertContains(page, "Cancel application")
        response = self.client.post(self.cancel_url(application))

        self.assertRedirects(response, reverse("events:student_application_list"))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.CANCELLED)
        self.assertEqual(self.event.approved_count, 0)

    def test_student_can_cancel_from_my_applications_page(self):
        application = Application.objects.create(event=self.event, student=self.student)
        self.client.force_login(self.student)

        page = self.client.get(reverse("events:student_application_list"))

        self.assertEqual(page.status_code, 200)
        self.assertContains(page, self.event.title)
        self.assertContains(page, "Cancel application")
        response = self.client.post(self.cancel_url(application))

        self.assertRedirects(response, reverse("events:student_application_list"))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.CANCELLED)
        self.assertContains(self.client.get(reverse("events:student_application_list")), "Cancelled")

    def test_student_cannot_cancel_another_students_application(self):
        application = Application.objects.create(event=self.event, student=self.other_student)
        self.client.force_login(self.student)

        response = self.client.post(self.cancel_url(application))

        self.assertEqual(response.status_code, 404)
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.PENDING)

    def test_rejected_application_cannot_be_cancelled(self):
        application = Application.objects.create(
            event=self.event,
            student=self.student,
            status=Application.Status.REJECTED,
        )
        self.client.force_login(self.student)

        response = self.client.post(self.cancel_url(application))

        self.assertRedirects(response, reverse("events:student_application_list"))
        application.refresh_from_db()
        self.assertEqual(application.status, Application.Status.REJECTED)
