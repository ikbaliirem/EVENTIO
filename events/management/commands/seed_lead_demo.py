"""Demo data for trying the club lead screens.

    python manage.py seed_lead_demo

Creates (or reuses) a club lead ``lead`` / ``lead12345`` with a club and a few
events, plus two students with applications. Safe to run more than once.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from events.models import Application, Club, ClubMembership, Event, User


class Command(BaseCommand):
    help = "Create demo data for the club lead event screens."

    def handle(self, *args, **options):
        manager, _ = User.objects.get_or_create(
            username="manager", defaults={"role": User.Role.SYSTEM_MANAGER}
        )
        lead, created = User.objects.get_or_create(
            username="lead",
            defaults={"role": User.Role.CLUB_ADMIN, "first_name": "Club", "last_name": "Lead"},
        )
        if created:
            lead.set_password("lead12345")
            lead.save()

        club, _ = Club.objects.get_or_create(
            name="Software Engineering Club", defaults={"created_by": manager}
        )
        ClubMembership.objects.update_or_create(
            club=club, user=lead, defaults={"role": ClubMembership.Role.LEAD}
        )

        students = []
        for i in (1, 2, 3):
            student, made = User.objects.get_or_create(
                username=f"student{i}",
                defaults={
                    "student_number": f"2302080{i:02d}",
                    "email": f"student{i}@example.com",
                },
            )
            if made:
                student.set_password("student12345")
                student.save()
            students.append(student)

        now = timezone.localtime().replace(minute=0, second=0, microsecond=0)
        specs = [
            ("Intro to Django Workshop", 5, 40, Event.Status.PUBLISHED, "Lab B-204"),
            ("Git & GitHub for Teams", 12, 25, Event.Status.PUBLISHED, "Conference Hall"),
            ("Spring Hackathon (planning)", 30, 60, Event.Status.DRAFT, "Library, 2nd floor"),
            ("Welcome Meetup", -20, 80, Event.Status.COMPLETED, "Cafeteria"),
        ]
        for title, days, capacity, status, location in specs:
            start = now + timedelta(days=days, hours=14 - now.hour)
            event, _ = Event.objects.get_or_create(
                club=club,
                title=title,
                defaults=dict(
                    description=f"{title} organised by {club.name}.",
                    location=location,
                    start_at=start,
                    end_at=start + timedelta(hours=2),
                    capacity=capacity,
                    status=status,
                    created_by=lead,
                ),
            )
            if title == "Intro to Django Workshop":
                for student, app_status in zip(
                    students,
                    [Application.Status.APPROVED, Application.Status.APPROVED, Application.Status.PENDING],
                ):
                    Application.objects.get_or_create(
                        event=event, student=student, defaults={"status": app_status}
                    )

        self.stdout.write(self.style.SUCCESS(
            "Demo ready. Log in at /login/ as lead / lead12345"
        ))
