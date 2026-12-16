"""US17: e-mail is required on registration."""

from django.test import TestCase
from django.urls import reverse

from events.models import User


class RegisterEmailTests(TestCase):
    url = reverse("register")

    def data(self, **overrides):
        data = {
            "username": "newstudent",
            "first_name": "Ayşe",
            "last_name": "Yılmaz",
            "email": "ayse@ostimteknik.edu.tr",
            "student_number": "240208001",
            "password1": "Str0ng-Passw0rd!",
            "password2": "Str0ng-Passw0rd!",
        }
        data.update(overrides)
        return data

    def test_register_page_marks_email_as_required(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'type="email"')
        self.assertContains(response, "required")
        self.assertContains(response, "We send you an e-mail when a club approves or rejects")

    def test_register_with_email_creates_student_and_logs_in(self):
        response = self.client.post(self.url, self.data())
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username="newstudent")
        self.assertEqual(user.email, "ayse@ostimteknik.edu.tr")
        self.assertEqual(user.role, User.Role.STUDENT)
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_missing_email_shows_clear_error(self):
        response = self.client.post(self.url, self.data(email=""))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Please enter your e-mail address.")
        self.assertContains(response, "is-invalid")
        self.assertFalse(User.objects.filter(username="newstudent").exists())

    def test_blank_spaces_count_as_missing(self):
        response = self.client.post(self.url, self.data(email="   "))
        self.assertContains(response, "Please enter your e-mail address.")
        self.assertFalse(User.objects.filter(username="newstudent").exists())

    def test_invalid_email_shows_clear_error(self):
        for bad in ("ayse", "ayse@", "@ostimteknik.edu.tr", "ayse@@ostim", "ayse ostim.edu.tr"):
            with self.subTest(email=bad):
                response = self.client.post(self.url, self.data(email=bad))
                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Please enter a valid e-mail address")
        self.assertFalse(User.objects.filter(username="newstudent").exists())

    def test_other_fields_kept_after_email_error(self):
        response = self.client.post(self.url, self.data(email=""))
        self.assertContains(response, 'value="newstudent"')
        self.assertContains(response, 'value="240208001"')

    def test_email_domain_is_saved_in_lower_case(self):
        self.client.post(self.url, self.data(email="  Ayse@OSTIMTEKNIK.edu.tr "))
        self.assertEqual(User.objects.get(username="newstudent").email, "Ayse@ostimteknik.edu.tr")
