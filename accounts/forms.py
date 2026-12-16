from django import forms
from django.contrib.auth.forms import UserCreationForm

from events.models import User


class RegisterForm(UserCreationForm):
    # US17: every new student needs an e-mail address so decision e-mails (US9) reach them.
    email = forms.EmailField(
        required=True,
        label="E-mail",
        max_length=254,
        help_text="Required. We send you an e-mail when a club approves or rejects your application.",
        error_messages={
            "required": "Please enter your e-mail address. Without it you cannot get decision e-mails.",
            "invalid": "Please enter a valid e-mail address, for example name@ostimteknik.edu.tr.",
        },
        widget=forms.EmailInput(attrs={"autocomplete": "email", "placeholder": "name@example.com"}),
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "student_number")

    def clean_email(self):
        email = self.cleaned_data["email"].strip()
        # Keep the address as typed, but store the domain part in lower case.
        local, _, domain = email.rpartition("@")
        return f"{local}@{domain.lower()}"
