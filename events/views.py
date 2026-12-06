from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils import timezone
from django.views.generic import ListView

from .models import Event


class UpcomingEventListView(LoginRequiredMixin, ListView):
    """US3: published events that have not started yet, soonest first."""

    template_name = "events/upcoming_list.html"
    context_object_name = "events"

    def get_queryset(self):
        return (
            Event.objects.filter(
                status=Event.Status.PUBLISHED,
                start_at__gte=timezone.now(),
            )
            .select_related("club")
            .order_by("start_at")
        )