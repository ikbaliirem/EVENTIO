"""Tests for US7: students filter upcoming events by club and date."""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Club, Event, User


class StudentEventFilterTests(TestCase):
    url = reverse("events:student_event_list")

    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(
            "manager", password="pass12345", role=User.Role.SYSTEM_MANAGER
        )
        cls.student = User.objects.create_user("student", password="pass12345")
        cls.software = Club.objects.create(name="Software Club", created_by=cls.manager)
        cls.chess = Club.objects.create(name="Chess Club", created_by=cls.manager)

        today = timezone.localdate()
        cls.day10 = today + timedelta(days=10)
        cls.day20 = today + timedelta(days=20)

        def make(club, title, day):
            start = timezone.make_aware(
                timezone.datetime(day.year, day.month, day.day, 12, 0)
            )
            return Event.objects.create(
                club=club,
                title=title,
                start_at=start,
                end_at=start + timedelta(hours=2),
                capacity=10,
                status=Event.Status.PUBLISHED,
                created_by=cls.manager,
            )

        cls.django_early = make(cls.software, "Django Workshop", cls.day10)
        cls.django_late = make(cls.software, "Hackathon Night", cls.day20)
        cls.chess_early = make(cls.chess, "Blitz Tournament", cls.day10)

    def setUp(self):
        self.client.force_login(self.student)

    def titles(self, **params):
        response = self.client.get(self.url, params)
        self.assertEqual(response.status_code, 200)
        return {event.title for event in response.context["events"]}, response

    def test_without_filters_all_upcoming_events_are_listed(self):
        titles, response = self.titles()
        self.assertEqual(titles, {"Django Workshop", "Hackathon Night", "Blitz Tournament"})
        self.assertContains(response, "All clubs")

    def test_filter_by_club(self):
        titles, _ = self.titles(club=self.chess.pk)
        self.assertEqual(titles, {"Blitz Tournament"})

    def test_filter_by_date_range(self):
        titles, _ = self.titles(date_from=self.day10.isoformat(), date_to=self.day10.isoformat())
        self.assertEqual(titles, {"Django Workshop", "Blitz Tournament"})
        titles, _ = self.titles(date_from=self.day20.isoformat())
        self.assertEqual(titles, {"Hackathon Night"})

    def test_club_and_date_filters_combine(self):
        titles, response = self.titles(
            club=self.software.pk,
            date_from=self.day20.isoformat(),
            date_to=self.day20.isoformat(),
        )
        self.assertEqual(titles, {"Hackathon Night"})
        self.assertContains(response, "Clear filters")

    def test_empty_result_shows_clear_message(self):
        titles, response = self.titles(club=self.chess.pk, date_from=self.day20.isoformat())
        self.assertEqual(titles, set())
        self.assertContains(response, "No events match your filters.")
        self.assertContains(response, "Show all events")

    def test_end_date_before_start_date_is_rejected(self):
        _, response = self.titles(
            date_from=self.day20.isoformat(), date_to=self.day10.isoformat()
        )
        self.assertContains(response, "The end date must be on or after the start date.")

    def test_pagination_links_keep_filters(self):
        for i in range(21):
            start = timezone.now() + timedelta(days=30, hours=i)
            Event.objects.create(
                club=self.software,
                title=f"Extra {i}",
                start_at=start,
                end_at=start + timedelta(hours=1),
                capacity=5,
                status=Event.Status.PUBLISHED,
                created_by=self.manager,
            )
        response = self.client.get(self.url, {"club": self.software.pk})
        self.assertContains(response, f"club={self.software.pk}&amp;page=2")
