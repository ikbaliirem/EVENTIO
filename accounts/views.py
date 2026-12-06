from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect, render
from django.urls import reverse

from events.models import User
from events.permissions import lead_clubs

from .forms import RegisterForm


def role_home_url(user):
    """Where a user lands after login, depending on the role."""
    if user.role == User.Role.CLUB_ADMIN and lead_clubs(user).exists():
        return "events:lead_event_list"
    return "home"


class RoleLoginView(LoginView):
    redirect_authenticated_user = True

    def get_success_url(self):
        return self.get_redirect_url() or reverse(role_home_url(self.request.user))


def register(request):
    if request.user.is_authenticated:
        return redirect(role_home_url(request.user))
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        return redirect(role_home_url(user))
    return render(request, "registration/register.html", {"form": form})


@login_required
def home(request):
    return render(request, "accounts/home.html")