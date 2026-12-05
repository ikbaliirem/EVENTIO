"""Who may manage which club's events.

A user manages a club's events when they hold a ``ClubMembership`` with the
``lead`` role for that club. The ``User.role`` field is not enough on its own,
because a club lead must only touch their own club's events.
"""

from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied

from .models import Club, ClubMembership, Event


def lead_clubs(user):
    """Clubs the user leads. Empty queryset for anonymous users."""
    if not user.is_authenticated:
        return Club.objects.none()
    return Club.objects.filter(
        memberships__user=user,
        memberships__role=ClubMembership.Role.LEAD,
    ).distinct()


def is_club_lead(user, club):
    """True if the user is a lead of this specific club."""
    if not user.is_authenticated:
        return False
    return ClubMembership.objects.filter(
        user=user,
        club=club,
        role=ClubMembership.Role.LEAD,
    ).exists()


def events_managed_by(user):
    """Events the user is allowed to edit or delete."""
    return Event.objects.filter(club__in=lead_clubs(user))


class ClubLeadRequiredMixin(LoginRequiredMixin):
    """Logged-in users who lead at least one club. Others get 403."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not lead_clubs(request.user).exists():
            raise PermissionDenied("Only club leads can manage events.")
        return super().dispatch(request, *args, **kwargs)
