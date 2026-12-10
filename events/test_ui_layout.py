"""US13: every main page uses the shared Bootstrap base template."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Application, Club, ClubMembership, Event, User

BOOTSTRAP_CSS = "cdn.jsdelivr.net/npm/bootstrap@5.3.9/dist/css/bootstrap.min.css"
BOOTSTRAP_JS = "cdn.jsdelivr.net/npm/bootstrap@5.3.9/dist/js/bootstrap.bundle.min.js"
VIEWPORT = '<meta name="viewport" content="width=device-width, initial-scale=1">'


class SharedLayoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        manager = User.objects.create_user("manager", password="pass12345")
        cls.lead = User.objects.create_user("lead", password="pass12345", role=User.Role.CLUB_ADMIN)
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.club = Club.objects.create(name="Software Club", created_by=manager)
        ClubMembership.objects.create(club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD)
        start = timezone.now() + timedelta(days=5)
        cls.event = Event.objects.create(
            club=cls.club,
            title="Django Workshop",
            location="Lab B-204",
            start_at=start,
            end_at=start + timedelta(hours=2),
            capacity=10,
            status=Event.Status.PUBLISHED,
            created_by=cls.lead,
        )
        Application.objects.create(event=cls.event, student=cls.student)

    def assertUsesSharedLayout(self, url):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, url)
        self.assertTemplateUsed(response, "events/base.html")
        self.assertContains(response, BOOTSTRAP_CSS)
        self.assertContains(response, BOOTSTRAP_JS)
        self.assertContains(response, VIEWPORT, html=False)
        self.assertContains(response, 'class="navbar')
        return response

    def test_public_pages(self):
        for name in ("login", "register"):
            with self.subTest(page=name):
                self.assertUsesSharedLayout(reverse(name))

    def test_student_pages(self):
        self.client.force_login(self.student)
        for url in (
            reverse("events:student_event_list"),
            reverse("events:club_profile", args=[self.club.pk]),
            reverse("account_home"),
        ):
            with self.subTest(url=url):
                self.assertUsesSharedLayout(url)

    def test_club_lead_pages(self):
        self.client.force_login(self.lead)
        for url in (
            reverse("events:lead_event_list"),
            reverse("events:lead_event_create"),
            reverse("events:lead_event_edit", args=[self.event.pk]),
            reverse("events:lead_event_delete", args=[self.event.pk]),
            reverse("events:lead_application_list", args=[self.event.pk]),
            reverse("events:club_profile_edit", args=[self.club.pk]),
        ):
            with self.subTest(url=url):
                self.assertUsesSharedLayout(url)

    def test_login_page_links_to_register(self):
        response = self.client.get(reverse("login"))
        self.assertTemplateUsed(response, "registration/login.html")
        self.assertContains(response, f'href="{reverse("register")}"')

    def test_form_fields_get_bootstrap_classes(self):
        self.client.force_login(self.lead)
        response = self.client.get(reverse("events:lead_event_create"))
        self.assertContains(response, 'class="form-control"')
        self.assertContains(response, 'class="form-select"')

    def test_invalid_field_is_highlighted(self):
        response = self.client.post(reverse("login"), {"username": "", "password": ""})
        self.assertContains(response, "is-invalid")
        self.assertContains(response, "invalid-feedback")

    def test_error_messages_use_bootstrap_alerts(self):
        self.client.force_login(self.lead)
        past = timezone.now() - timedelta(days=3)
        old = Event.objects.create(
            club=self.club, title="Old", start_at=past, end_at=past + timedelta(hours=1),
            capacity=5, status=Event.Status.COMPLETED, created_by=self.lead,
        )
        response = self.client.get(reverse("events:lead_event_edit", args=[old.pk]), follow=True)
        self.assertContains(response, "alert alert-danger")


class TesterNotesTests(TestCase):
    """Notes added to US13: 403 page with a way back and 'places left' text."""

    @classmethod
    def setUpTestData(cls):
        manager = User.objects.create_user("manager", password="pass12345")
        cls.lead = User.objects.create_user("lead", password="pass12345", role=User.Role.CLUB_ADMIN)
        cls.lead_without_club = User.objects.create_user(
            "nolead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.other = User.objects.create_user("other", password="pass12345")
        cls.club = Club.objects.create(name="Software Club", created_by=manager)
        ClubMembership.objects.create(club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD)

    def make_event(self, title, capacity, approved=0):
        start = timezone.now() + timedelta(days=5)
        event = Event.objects.create(
            club=self.club, title=title, start_at=start, end_at=start + timedelta(hours=2),
            capacity=capacity, status=Event.Status.PUBLISHED, created_by=self.lead,
        )
        for i in range(approved):
            student = User.objects.create_user(f"{title}-{i}", password="pass12345")
            Application.objects.create(event=event, student=student, status=Application.Status.APPROVED)
        return event

    def test_student_sees_places_left_instead_of_approved_count(self):
        self.make_event("Five", capacity=5)
        self.make_event("One", capacity=3, approved=2)
        self.make_event("Full", capacity=2, approved=2)
        self.client.force_login(self.student)
        response = self.client.get(reverse("events:student_event_list"))
        self.assertContains(response, "5 places left")
        self.assertContains(response, "1 place left")
        self.assertContains(response, "No places left")
        self.assertNotContains(response, "approved</span>")

    def test_403_page_uses_layout_and_links_student_back(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("events:lead_event_list"))
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403.html")
        self.assertTemplateUsed(response, "events/base.html")
        self.assertContains(response, "Only club leads can manage events.", status_code=403)
        self.assertContains(
            response, f'href="{reverse("events:student_event_list")}"', status_code=403
        )

    def test_403_page_for_lead_without_club_explains_and_links_home(self):
        self.client.force_login(self.lead_without_club)
        response = self.client.get(reverse("events:lead_event_create"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Lead</strong> membership", status_code=403)
        self.assertContains(response, f'href="{reverse("account_home")}"', status_code=403)

    def test_403_page_for_lead_on_student_page(self):
        self.client.force_login(self.lead)
        response = self.client.get(reverse("events:student_event_list"))
        self.assertEqual(response.status_code, 403)
        self.assertContains(response, "Only students can apply for events.", status_code=403)
