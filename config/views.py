"""Shared landing pages for authenticated users."""

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect

from events.models import User


@login_required
def home(request):
    """Send each account type to the screen it can use."""
    if request.user.is_staff:
        return redirect("admin:index")
    if request.user.role == User.Role.CLUB_ADMIN:
        return redirect("events:lead_event_list")
    return redirect("events:student_event_list")
