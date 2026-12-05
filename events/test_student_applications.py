"""Tests for student event browsing and applications."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, Event, User


class StudentApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            "manager", password="pass12345", role=User.Role.SYSTEM_MANAGER
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.other_student = User.objects.create_user("other", password="pass12345")
        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)

    def make_event(self, **overrides):
        start = timezone.now() + timedelta(days=7)
        data = {
            "club": self.club,
            "title": "Django Workshop",
            "description": "Intro to Django",
            "location": "Room 204",
            "start_at": start,
            "end_at": start + timedelta(hours=2),
            "capacity": 2,
            "status": Event.Status.PUBLISHED,
            "created_by": self.manager,
        }
        data.update(overrides)
        return Event.objects.create(**data)

    def test_student_list_shows_only_upcoming_published_events(self):
        upcoming = self.make_event(title="Upcoming")
        self.make_event(title="Draft", status=Event.Status.DRAFT)
        past_start = timezone.now() - timedelta(days=1)
        self.make_event(
            title="Past",
            start_at=past_start,
            end_at=past_start + timedelta(hours=2),
        )
        self.client.force_login(self.student)

        response = self.client.get(reverse("events:student_event_list"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upcoming")
        self.assertNotContains(response, "Draft")
        self.assertNotContains(response, "Past")
        self.assertContains(response, reverse("events:student_event_apply", args=[upcoming.pk]))

    def test_application_is_saved_as_pending(self):
        event = self.make_event()
        self.client.force_login(self.student)

        response = self.client.post(reverse("events:student_event_apply", args=[event.pk]))

        self.assertRedirects(response, reverse("events:student_event_list"))
        application = Application.objects.get(event=event, student=self.student)
        self.assertEqual(application.status, Application.Status.PENDING)

    def test_full_event_rejects_application(self):
        event = self.make_event(capacity=1)
        Application.objects.create(
            event=event,
            student=self.other_student,
            status=Application.Status.APPROVED,
        )
        self.client.force_login(self.student)

        response = self.client.post(reverse("events:student_event_apply", args=[event.pk]))

        self.assertRedirects(response, reverse("events:student_event_list"))
        self.assertFalse(Application.objects.filter(event=event, student=self.student).exists())
        self.assertContains(self.client.get(reverse("events:student_event_list")), "Full")

    def test_student_cannot_apply_twice_even_after_rejection(self):
        event = self.make_event()
        Application.objects.create(
            event=event,
            student=self.student,
            status=Application.Status.REJECTED,
        )
        self.client.force_login(self.student)

        response = self.client.post(reverse("events:student_event_apply", args=[event.pk]))

        self.assertRedirects(response, reverse("events:student_event_list"))
        self.assertEqual(Application.objects.filter(event=event, student=self.student).count(), 1)

    def test_list_shows_existing_application_state(self):
        event = self.make_event()
        Application.objects.create(event=event, student=self.student)
        self.client.force_login(self.student)

        response = self.client.get(reverse("events:student_event_list"))

        self.assertContains(response, "Applied · Pending")
        self.assertNotContains(response, reverse("events:student_event_apply", args=[event.pk]))

    def test_only_students_can_browse_or_apply(self):
        event = self.make_event()
        self.client.force_login(self.manager)

        list_response = self.client.get(reverse("events:student_event_list"))
        apply_response = self.client.post(reverse("events:student_event_apply", args=[event.pk]))

        self.assertEqual(list_response.status_code, 403)
        self.assertEqual(apply_response.status_code, 403)
        self.assertFalse(Application.objects.exists())

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("events:student_event_list"))

        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_closed_event_rejects_application(self):
        event = self.make_event(status=Event.Status.DRAFT)
        self.client.force_login(self.student)

        response = self.client.post(reverse("events:student_event_apply", args=[event.pk]))

        self.assertRedirects(response, reverse("events:student_event_list"))
        self.assertFalse(Application.objects.filter(event=event, student=self.student).exists())

    def test_past_event_rejects_application(self):
        past_start = timezone.now() - timedelta(days=1)
        event = self.make_event(
            start_at=past_start,
            end_at=past_start + timedelta(hours=2),
        )
        self.client.force_login(self.student)

        response = self.client.post(reverse("events:student_event_apply", args=[event.pk]))

        self.assertRedirects(response, reverse("events:student_event_list"))
        self.assertFalse(Application.objects.filter(event=event, student=self.student).exists())

    def test_apply_route_does_not_accept_get(self):
        event = self.make_event()
        self.client.force_login(self.student)

        response = self.client.get(reverse("events:student_event_apply", args=[event.pk]))

        self.assertEqual(response.status_code, 405)
