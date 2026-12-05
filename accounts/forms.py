from django import forms
from django.contrib.auth.forms import UserCreationForm

from events.models import User


class RegisterForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "student_number")