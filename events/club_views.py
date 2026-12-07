"""Authenticated club profile pages and lead-only description editing."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse
from django.views.generic import DetailView, UpdateView

from .forms import ClubDescriptionForm
from .models import Club, Event
from .permissions import lead_clubs, is_club_lead


class ClubProfileView(LoginRequiredMixin, DetailView):
    """Show a club profile and its published events to any signed-in user."""

    model = Club
    template_name = "events/club/profile.html"
    context_object_name = "club"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["events"] = self.object.events.filter(
            status=Event.Status.PUBLISHED
        ).order_by("start_at")
        context["can_edit_description"] = is_club_lead(self.request.user, self.object)
        return context


class ClubDescriptionUpdateView(LoginRequiredMixin, UpdateView):
    """Allow only this club's lead to update its description."""

    model = Club
    form_class = ClubDescriptionForm
    template_name = "events/club/profile_form.html"
    context_object_name = "club"

    def get_queryset(self):
        # Scope the lookup as well as the UI: other users cannot edit by URL or POST.
        return lead_clubs(self.request.user)

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "Club description updated.")
        return response

    def get_success_url(self):
        return reverse("events:club_profile", kwargs={"pk": self.object.pk})
