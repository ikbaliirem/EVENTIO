"""Tests for deployment-specific user provisioning."""

from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse

from .models import User


class EnsureDeployAdminTests(TestCase):
    def test_command_skips_without_deployment_password(self):
        with patch.dict("os.environ", {}, clear=True):
            call_command("ensure_deploy_admin", stdout=StringIO())

        self.assertFalse(User.objects.exists())

    def test_command_creates_a_system_manager_superuser_only_once(self):
        env = {
            "DJANGO_SUPERUSER_USERNAME": "deployed-admin",
            "DJANGO_SUPERUSER_PASSWORD": "test-password-12345",
            "DJANGO_SUPERUSER_EMAIL": "admin@example.test",
        }
        with patch.dict("os.environ", env, clear=True):
            call_command("ensure_deploy_admin", stdout=StringIO())
            call_command("ensure_deploy_admin", stdout=StringIO())

        admin = User.objects.get(username="deployed-admin")
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.check_password("test-password-12345"))
        self.assertEqual(admin.role, User.Role.SYSTEM_MANAGER)
        self.assertEqual(User.objects.count(), 1)

    def test_command_does_not_elevate_an_existing_regular_account(self):
        User.objects.create_user("deployed-admin", password="existing-password")
        env = {
            "DJANGO_SUPERUSER_USERNAME": "deployed-admin",
            "DJANGO_SUPERUSER_PASSWORD": "test-password-12345",
        }

        with patch.dict("os.environ", env, clear=True):
            with self.assertRaises(CommandError):
                call_command("ensure_deploy_admin", stdout=StringIO())

        self.assertFalse(User.objects.get(username="deployed-admin").is_superuser)


class RoleHomeTests(TestCase):
    def test_students_and_club_leads_get_their_own_home_page(self):
        student = User.objects.create_user("student")
        lead = User.objects.create_user("lead", role=User.Role.CLUB_ADMIN)

        for user, destination in (
            (student, reverse("events:student_event_list")),
            (lead, reverse("events:lead_event_list")),
        ):
            with self.subTest(role=user.role):
                self.client.force_login(user)
                response = self.client.get(reverse("home"))
                self.assertRedirects(response, destination, fetch_redirect_response=False)

    def test_staff_users_are_sent_to_admin(self):
        admin = User.objects.create_superuser("admin", "admin@example.test", "password")
        self.client.force_login(admin)

        response = self.client.get(reverse("home"))

        self.assertRedirects(response, reverse("admin:index"), fetch_redirect_response=False)
