"""Tests for the club lead event screens (create, edit, delete)."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, ClubMembership, Event, Notification, User

FMT = "%Y-%m-%dT%H:%M"


def local(dt):
    """Format an aware datetime the way a datetime-local input sends it."""
    return timezone.localtime(dt).strftime(FMT)


class ClubLeadEventTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            "manager", password="pass12345", role=User.Role.SYSTEM_MANAGER
        )
        cls.lead = User.objects.create_user("lead", password="pass12345", role=User.Role.CLUB_ADMIN)
        cls.other_lead = User.objects.create_user(
            "otherlead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.student2 = User.objects.create_user("student2", password="pass12345")

        cls.club = Club.objects.create(name="Software Club", created_by=cls.manager)
        cls.other_club = Club.objects.create(name="Chess Club", created_by=cls.manager)
        ClubMembership.objects.create(club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD)
        ClubMembership.objects.create(
            club=cls.other_club, user=cls.other_lead, role=ClubMembership.Role.LEAD
        )
        # A plain member of the club is not a lead.
        ClubMembership.objects.create(
            club=cls.club, user=cls.student2, role=ClubMembership.Role.MEMBER
        )

    def make_event(self, club=None, days=7, status=Event.Status.PUBLISHED, **extra):
        start = timezone.now() + timedelta(days=days)
        data = dict(
            club=club or self.club,
            title="Django Workshop",
            description="Intro",
            location="B-204",
            start_at=start,
            end_at=start + timedelta(hours=2),
            capacity=30,
            status=status,
            created_by=self.lead,
        )
        data.update(extra)
        return Event.objects.create(**data)

    def form_data(self, **overrides):
        start = timezone.now() + timedelta(days=10)
        data = {
            "club": self.club.pk,
            "title": "Git Basics",
            "description": "Hands-on session",
            "location": "Lab 3",
            "start_at": local(start),
            "end_at": local(start + timedelta(hours=2)),
            "capacity": 25,
            "status": Event.Status.PUBLISHED,
        }
        data.update(overrides)
        return data


class AccessTests(ClubLeadEventTestBase):
    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse("events:lead_event_create"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_student_gets_403(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(reverse("events:lead_event_create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("events:lead_event_list")).status_code, 403)

    def test_plain_member_is_not_a_lead(self):
        self.client.force_login(self.student2)
        self.assertEqual(self.client.get(reverse("events:lead_event_create")).status_code, 403)

    def test_lead_cannot_touch_other_clubs_event(self):
        event = self.make_event(club=self.other_club, created_by=self.other_lead)
        self.client.force_login(self.lead)
        edit = self.client.get(reverse("events:lead_event_edit", args=[event.pk]))
        delete = self.client.post(reverse("events:lead_event_delete", args=[event.pk]))
        self.assertEqual(edit.status_code, 404)
        self.assertEqual(delete.status_code, 404)
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())

    def test_list_shows_only_own_club_events(self):
        self.make_event(title="Mine")
        self.make_event(club=self.other_club, title="Theirs", created_by=self.other_lead)
        self.client.force_login(self.lead)
        response = self.client.get(reverse("events:lead_event_list"))
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Theirs")


class CreateEventTests(ClubLeadEventTestBase):
    def setUp(self):
        self.client.force_login(self.lead)
        self.url = reverse("events:lead_event_create")

    def test_form_renders(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'type="datetime-local"')

    def test_create_valid_event(self):
        response = self.client.post(self.url, self.form_data())
        self.assertRedirects(response, reverse("events:lead_event_list"))
        event = Event.objects.get(title="Git Basics")
        self.assertEqual(event.club, self.club)
        self.assertEqual(event.created_by, self.lead)
        self.assertEqual(event.status, Event.Status.PUBLISHED)
        self.assertEqual(event.capacity, 25)

    def test_create_as_draft(self):
        self.client.post(self.url, self.form_data(status=Event.Status.DRAFT))
        self.assertEqual(Event.objects.get().status, Event.Status.DRAFT)

    def test_cannot_create_for_club_you_do_not_lead(self):
        response = self.client.post(self.url, self.form_data(club=self.other_club.pk))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.exists())

    def test_end_must_be_after_start(self):
        start = timezone.now() + timedelta(days=3)
        data = self.form_data(start_at=local(start), end_at=local(start - timedelta(hours=1)))
        response = self.client.post(self.url, data)
        self.assertContains(response, "must end after it starts")
        self.assertFalse(Event.objects.exists())

    def test_start_cannot_be_in_past(self):
        start = timezone.now() - timedelta(days=1)
        data = self.form_data(start_at=local(start), end_at=local(start + timedelta(hours=2)))
        response = self.client.post(self.url, data)
        self.assertContains(response, "cannot start in the past")
        self.assertFalse(Event.objects.exists())

    def test_capacity_must_be_positive(self):
        response = self.client.post(self.url, self.form_data(capacity=0))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.exists())

    def test_required_fields(self):
        response = self.client.post(self.url, self.form_data(title="   ", location=""))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Event.objects.exists())

    def test_cannot_create_completed_or_cancelled(self):
        for status in (Event.Status.COMPLETED, Event.Status.CANCELLED):
            self.client.post(self.url, self.form_data(status=status))
        self.assertFalse(Event.objects.exists())


class EditEventTests(ClubLeadEventTestBase):
    def setUp(self):
        self.client.force_login(self.lead)
        self.event = self.make_event()
        self.url = reverse("events:lead_event_edit", args=[self.event.pk])

    def edit_data(self, **overrides):
        data = {
            "title": self.event.title,
            "description": self.event.description,
            "location": self.event.location,
            "start_at": local(self.event.start_at),
            "end_at": local(self.event.end_at),
            "capacity": self.event.capacity,
            "status": self.event.status,
        }
        data.update(overrides)
        return data

    def test_form_is_prefilled(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'value="Django Workshop"')
        self.assertContains(response, local(self.event.start_at))

    def test_edit_title_and_capacity(self):
        response = self.client.post(self.url, self.edit_data(title="Django Workshop II", capacity=40))
        self.assertRedirects(response, reverse("events:lead_event_list"))
        self.event.refresh_from_db()
        self.assertEqual(self.event.title, "Django Workshop II")
        self.assertEqual(self.event.capacity, 40)

    def test_club_cannot_be_changed(self):
        self.client.post(self.url, self.edit_data(club=self.other_club.pk))
        self.event.refresh_from_db()
        self.assertEqual(self.event.club, self.club)

    def test_capacity_not_below_approved(self):
        for student in (self.student, self.student2):
            Application.objects.create(
                event=self.event, student=student, status=Application.Status.APPROVED
            )
        response = self.client.post(self.url, self.edit_data(capacity=1))
        self.assertContains(response, "Capacity cannot be lower than 2")
        self.event.refresh_from_db()
        self.assertEqual(self.event.capacity, 30)

    def test_capacity_can_equal_approved(self):
        Application.objects.create(
            event=self.event, student=self.student, status=Application.Status.APPROVED
        )
        self.client.post(self.url, self.edit_data(capacity=1))
        self.event.refresh_from_db()
        self.assertEqual(self.event.capacity, 1)

    def test_cannot_go_back_to_draft_after_applications(self):
        Application.objects.create(event=self.event, student=self.student)
        response = self.client.post(self.url, self.edit_data(status=Event.Status.DRAFT))
        self.assertContains(response, "cannot go back to draft")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Event.Status.PUBLISHED)

    def test_publish_a_draft(self):
        draft = self.make_event(status=Event.Status.DRAFT, title="Draft one")
        url = reverse("events:lead_event_edit", args=[draft.pk])
        data = self.edit_data(title="Draft one", status=Event.Status.PUBLISHED)
        data.update(start_at=local(draft.start_at), end_at=local(draft.end_at))
        self.client.post(url, data)
        draft.refresh_from_db()
        self.assertEqual(draft.status, Event.Status.PUBLISHED)

    def test_time_change_notifies_active_applicants(self):
        Application.objects.create(event=self.event, student=self.student)
        Application.objects.create(
            event=self.event, student=self.student2, status=Application.Status.REJECTED
        )
        new_start = self.event.start_at + timedelta(days=1)
        self.client.post(
            self.url,
            self.edit_data(start_at=local(new_start), end_at=local(new_start + timedelta(hours=2))),
        )
        self.assertEqual(Notification.objects.count(), 1)
        notification = Notification.objects.get()
        self.assertEqual(notification.recipient, self.student)
        self.assertIn("time", notification.message)

    def test_title_change_does_not_notify(self):
        Application.objects.create(event=self.event, student=self.student)
        self.client.post(self.url, self.edit_data(title="New title"))
        self.assertFalse(Notification.objects.exists())

    def test_past_event_start_kept_when_unchanged(self):
        """Editing other fields must not fail just because time passes."""
        response = self.client.post(self.url, self.edit_data(description="Updated"))
        self.assertEqual(response.status_code, 302)

    def test_cannot_edit_ended_event(self):
        past = self.make_event(days=-3, title="Old")
        response = self.client.get(reverse("events:lead_event_edit", args=[past.pk]))
        self.assertRedirects(response, reverse("events:lead_event_list"))

    def test_cannot_edit_cancelled_or_completed_event(self):
        for status in (Event.Status.CANCELLED, Event.Status.COMPLETED):
            event = self.make_event(status=status)
            url = reverse("events:lead_event_edit", args=[event.pk])
            response = self.client.post(url, self.edit_data(title="Hacked", status=status))
            self.assertRedirects(response, reverse("events:lead_event_list"))
            event.refresh_from_db()
            self.assertNotEqual(event.title, "Hacked")


class DeleteEventTests(ClubLeadEventTestBase):
    def setUp(self):
        self.client.force_login(self.lead)
        self.event = self.make_event()
        self.url = reverse("events:lead_event_delete", args=[self.event.pk])

    def test_get_shows_confirmation_and_deletes_nothing(self):
        response = self.client.get(self.url)
        self.assertContains(response, "permanently deleted")
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())

    def test_delete_without_applications_removes_event(self):
        response = self.client.post(self.url)
        self.assertRedirects(response, reverse("events:lead_event_list"))
        self.assertFalse(Event.objects.filter(pk=self.event.pk).exists())

    def test_delete_with_applications_cancels_and_notifies(self):
        Application.objects.create(event=self.event, student=self.student)
        Application.objects.create(
            event=self.event, student=self.student2, status=Application.Status.APPROVED
        )
        confirm = self.client.get(self.url)
        self.assertContains(confirm, "cancelled")

        self.client.post(self.url)
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, Event.Status.CANCELLED)
        self.assertEqual(self.event.applications.count(), 2)
        self.assertEqual(
            set(Notification.objects.values_list("recipient__username", flat=True)),
            {"student", "student2"},
        )

    def test_cannot_delete_completed_event(self):
        event = self.make_event(status=Event.Status.COMPLETED)
        self.client.post(reverse("events:lead_event_delete", args=[event.pk]))
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())

    def test_cannot_delete_past_event(self):
        event = self.make_event(days=-5)
        self.client.post(reverse("events:lead_event_delete", args=[event.pk]))
        self.assertTrue(Event.objects.filter(pk=event.pk).exists())

    def test_student_cannot_delete(self):
        self.client.force_login(self.student)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Event.objects.filter(pk=self.event.pk).exists())
