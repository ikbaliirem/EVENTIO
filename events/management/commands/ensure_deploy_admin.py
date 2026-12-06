"""Create the first admin account from deployment environment variables."""

import os

from django.core.management.base import BaseCommand, CommandError

from events.models import User


class Command(BaseCommand):
    help = "Create the deployment admin once when credentials are configured."

    def handle(self, *args, **options):
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        email = os.environ.get(
            "DJANGO_SUPERUSER_EMAIL", "eventio-admin@eventio.invalid"
        )

        if not username or not password:
            self.stdout.write("Deployment admin credentials are not configured; skipped.")
            return

        existing = User.objects.filter(username=username).first()
        if existing:
            if not existing.is_superuser:
                raise CommandError(
                    f"Username {username!r} already exists and is not a superuser. "
                    "Choose a different DJANGO_SUPERUSER_USERNAME."
                )
            self.stdout.write(f"Deployment admin {username!r} already exists.")
            return

        User.objects.create_superuser(
            username=username,
            email=email,
            password=password,
            role=User.Role.SYSTEM_MANAGER,
        )
        self.stdout.write(self.style.SUCCESS(f"Created deployment admin {username!r}."))
