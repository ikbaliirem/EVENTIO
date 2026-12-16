"""US18: designed 404 page and the logged-in username in the menu."""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .models import Club, ClubMembership, Event, User


@override_settings(DEBUG=False)  # like the live site: Django only uses 404.html when DEBUG is off
class NotFoundPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        manager = User.objects.create_user("manager", password="pass12345")
        cls.student = User.objects.create_user("student1", password="pass12345")
        cls.lead = User.objects.create_user("lead", password="pass12345", role=User.Role.CLUB_ADMIN)
        cls.other_lead = User.objects.create_user(
            "otherlead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        club = Club.objects.create(name="Software Club", created_by=manager)
        other_club = Club.objects.create(name="Chess Club", created_by=manager)
        ClubMembership.objects.create(club=club, user=cls.lead, role=ClubMembership.Role.LEAD)
        ClubMembership.objects.create(
            club=other_club, user=cls.other_lead, role=ClubMembership.Role.LEAD
        )
        start = timezone.now() + timedelta(days=5)
        cls.other_event = Event.objects.create(
            club=other_club, title="Chess Night", start_at=start,
            end_at=start + timedelta(hours=2), capacity=10, created_by=cls.other_lead,
        )

    def assertDesigned404(self, response):
        self.assertEqual(response.status_code, 404)
        self.assertTemplateUsed(response, "404.html")
        self.assertTemplateUsed(response, "events/base.html")
        self.assertContains(response, "Page not found", status_code=404)
        self.assertContains(response, 'class="navbar', status_code=404)
        self.assertContains(response, f'href="{reverse("home")}"', status_code=404)
        self.assertContains(response, "Back to events", status_code=404)

    def test_unknown_url_for_anonymous_user(self):
        response = self.client.get("/this-page-does-not-exist/")
        self.assertDesigned404(response)
        self.assertContains(response, "/this-page-does-not-exist/", status_code=404)

    def test_unknown_url_for_student(self):
        self.client.force_login(self.student)
        self.assertDesigned404(self.client.get("/events/999999/nothing/"))

    def test_missing_object_inside_a_view(self):
        """get_object_or_404 in a view also shows the designed page."""
        self.client.force_login(self.lead)
        response = self.client.get(reverse("events:lead_event_edit", args=[self.other_event.pk]))
        self.assertDesigned404(response)

    def test_back_to_events_link_sends_each_role_to_its_events(self):
        self.client.force_login(self.student)
        self.assertRedirects(
            self.client.get(reverse("home")), reverse("events:student_event_list")
        )
        self.client.force_login(self.lead)
        self.assertRedirects(self.client.get(reverse("home")), reverse("events:lead_event_list"))

    def test_internal_error_text_is_not_shown(self):
        self.client.force_login(self.lead)
        response = self.client.get(reverse("events:lead_event_edit", args=[self.other_event.pk]))
        self.assertNotContains(response, "No Event matches", status_code=404)


class UsernameInMenuTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        manager = User.objects.create_user("manager", password="pass12345")
        cls.student = User.objects.create_user(
            "student1", password="pass12345", first_name="Mehmet", last_name="Kaya"
        )
        cls.lead = User.objects.create_user("lead", password="pass12345", role=User.Role.CLUB_ADMIN)
        club = Club.objects.create(name="Software Club", created_by=manager)
        ClubMembership.objects.create(club=club, user=cls.lead, role=ClubMembership.Role.LEAD)

    def menu_user(self, response):
        html = response.content.decode()
        start = html.index('data-testid="current-user"')
        logout = html.index("Log out", start)
        return html[start:logout]

    def test_student_username_shown_next_to_logout(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("events:student_event_list"))
        menu = self.menu_user(response)
        self.assertIn("student1", menu)
        self.assertIn("Logged in as", menu)
        self.assertIn("Mehmet Kaya", menu)

    def test_club_lead_username_shown(self):
        self.client.force_login(self.lead)
        response = self.client.get(reverse("events:lead_event_list"))
        self.assertIn("lead", self.menu_user(response))

    def test_no_username_when_logged_out(self):
        response = self.client.get(reverse("login"))
        self.assertNotContains(response, 'data-testid="current-user"')
        self.assertNotContains(response, "Log out")
