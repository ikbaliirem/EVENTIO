"""Access and content tests for club profile pages."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Club, ClubMembership, Event, User


class ClubProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("manager", password="pass12345")
        cls.lead = User.objects.create_user(
            "lead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.other_lead = User.objects.create_user(
            "otherlead", password="pass12345", role=User.Role.CLUB_ADMIN
        )
        cls.member = User.objects.create_user("member", password="pass12345")
        cls.club = Club.objects.create(
            name="Software Club", description="Build things together", created_by=cls.manager
        )
        cls.other_club = Club.objects.create(name="Chess Club", created_by=cls.manager)
        ClubMembership.objects.create(
            club=cls.club, user=cls.lead, role=ClubMembership.Role.LEAD
        )
        ClubMembership.objects.create(
            club=cls.club, user=cls.member, role=ClubMembership.Role.MEMBER
        )
        ClubMembership.objects.create(
            club=cls.other_club, user=cls.other_lead, role=ClubMembership.Role.LEAD
        )

        start_at = timezone.now() + timedelta(days=3)
        for title, status in (
            ("Published workshop", Event.Status.PUBLISHED),
            ("Draft workshop", Event.Status.DRAFT),
            ("Cancelled workshop", Event.Status.CANCELLED),
        ):
            Event.objects.create(
                club=cls.club,
                title=title,
                start_at=start_at,
                end_at=start_at + timedelta(hours=1),
                capacity=20,
                status=status,
                created_by=cls.lead,
            )

    def profile_url(self):
        return reverse("events:club_profile", args=[self.club.pk])

    def edit_url(self, club=None):
        return reverse("events:club_profile_edit", args=[(club or self.club).pk])

    def test_profile_requires_login(self):
        response = self.client.get(self.profile_url())
        self.assertRedirects(response, f"{reverse('login')}?next={self.profile_url()}")

    def test_logged_in_user_sees_profile_and_only_published_events(self):
        self.client.force_login(self.member)

        response = self.client.get(self.profile_url())

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Software Club")
        self.assertContains(response, "Build things together")
        self.assertContains(response, "Published workshop")
        self.assertNotContains(response, "Draft workshop")
        self.assertNotContains(response, "Cancelled workshop")
        self.assertNotContains(response, "Edit description")

    def test_club_lead_can_update_only_the_description(self):
        self.client.force_login(self.lead)

        response = self.client.post(
            self.edit_url(), {"description": "  A welcoming community.  ", "name": "Changed"}
        )

        self.assertRedirects(response, self.profile_url())
        self.club.refresh_from_db()
        self.assertEqual(self.club.description, "A welcoming community.")
        self.assertEqual(self.club.name, "Software Club")

    def test_member_cannot_edit_description(self):
        self.client.force_login(self.member)

        self.assertEqual(self.client.get(self.edit_url()).status_code, 404)
        self.assertEqual(
            self.client.post(self.edit_url(), {"description": "Unauthorized"}).status_code,
            404,
        )
        self.club.refresh_from_db()
        self.assertEqual(self.club.description, "Build things together")

    def test_lead_of_another_club_cannot_edit_this_club(self):
        self.client.force_login(self.other_lead)

        self.assertEqual(self.client.get(self.edit_url()).status_code, 404)
        self.assertEqual(
            self.client.post(self.edit_url(), {"description": "Unauthorized"}).status_code,
            404,
        )
