"""Club lead screens: list, create, edit and delete events.

Jira: "Club lead creates event", "Club lead edits and deletes event".

Kept in its own module so teammates can work in ``views.py`` (student side,
applications, announcements) without merge conflicts.
"""

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponseRedirect
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import CreateView, DeleteView, ListView, UpdateView

from .forms import EventForm
from .models import Application, Event, Notification
from .permissions import ClubLeadRequiredMixin, events_managed_by, lead_clubs

# Applicants who still expect the event to happen.
ACTIVE_APPLICATION_STATUSES = [Application.Status.PENDING, Application.Status.APPROVED]

# Fields students care about; changing them on a published event notifies applicants.
FIELDS_STUDENTS_CARE_ABOUT = {"start_at": "time", "end_at": "time", "location": "location"}


def lock_reason(event):
    """Why an event can no longer be edited or deleted, or None if it can."""
    if event.status == Event.Status.COMPLETED:
        return "This event is completed and kept in the archive."
    if event.status == Event.Status.CANCELLED:
        return "This event is cancelled."
    if event.end_at < timezone.now():
        return "This event has already ended and is kept in the archive."
    return None


def notify_applicants(event, message):
    """Create one in-app notification per active applicant. Returns the count."""
    applications = list(
        event.applications.filter(status__in=ACTIVE_APPLICATION_STATUSES).select_related("student")
    )
    Notification.objects.bulk_create(
        [
            Notification(recipient=app.student, application=app, message=message[:255])
            for app in applications
        ]
    )
    return len(applications)


class LeadEventListView(ClubLeadRequiredMixin, ListView):
    """All events of the clubs the user leads, with applicant counts."""

    template_name = "events/lead/event_list.html"
    context_object_name = "events"
    paginate_by = 20

    def get_queryset(self):
        qs = (
            events_managed_by(self.request.user)
            .select_related("club")
            .annotate(
                approved_total=Count(
                    "applications",
                    filter=Q(applications__status=Application.Status.APPROVED),
                ),
                pending_total=Count(
                    "applications",
                    filter=Q(applications__status=Application.Status.PENDING),
                ),
            )
        )
        club_id = self.request.GET.get("club", "")
        if club_id.isdigit():
            qs = qs.filter(club_id=club_id)
        status = self.request.GET.get("status", "")
        if status in Event.Status.values:
            qs = qs.filter(status=status)
        return qs.order_by("-start_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["clubs"] = lead_clubs(self.request.user)
        context["statuses"] = Event.Status.choices
        context["selected_club"] = self.request.GET.get("club", "")
        context["selected_status"] = self.request.GET.get("status", "")
        for event in context["events"]:
            event.is_locked = lock_reason(event) is not None
        return context


class LeadEventCreateView(ClubLeadRequiredMixin, CreateView):
    model = Event
    form_class = EventForm
    template_name = "events/lead/event_form.html"
    success_url = reverse_lazy("events:lead_event_list")

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        form.instance.created_by = self.request.user
        response = super().form_valid(form)
        if self.object.status == Event.Status.PUBLISHED:
            messages.success(self.request, f"“{self.object.title}” is published.")
        else:
            messages.success(self.request, f"“{self.object.title}” is saved as a draft.")
        return response


class ManagedEventMixin:
    """Loads one event the lead manages and blocks archived/cancelled ones.

    Must come after ClubLeadRequiredMixin so login and lead checks run first.
    Events of other clubs return 404, so leads cannot even probe them.
    """

    success_url = reverse_lazy("events:lead_event_list")
    blocked_action = "changed"

    def get_queryset(self):
        return events_managed_by(self.request.user).select_related("club")

    def get_object(self, queryset=None):
        if not hasattr(self, "_event"):
            self._event = super().get_object(queryset)
        return self._event

    def dispatch(self, request, *args, **kwargs):
        reason = lock_reason(self.get_object())
        if reason:
            messages.error(request, f"{reason} It cannot be {self.blocked_action}.")
            return HttpResponseRedirect(self.success_url)
        return super().dispatch(request, *args, **kwargs)


class LeadEventUpdateView(ClubLeadRequiredMixin, ManagedEventMixin, UpdateView):
    form_class = EventForm
    template_name = "events/lead/event_form.html"
    blocked_action = "edited"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        changed = {
            label
            for field, label in FIELDS_STUDENTS_CARE_ABOUT.items()
            if field in form.changed_data
        }
        with transaction.atomic():
            response = super().form_valid(form)
            notified = 0
            if changed and self.object.status == Event.Status.PUBLISHED:
                what = " and ".join(sorted(changed))
                notified = notify_applicants(
                    self.object,
                    f"“{self.object.title}” was updated: check the new {what}.",
                )
        text = f"“{self.object.title}” is updated."
        if notified:
            text += f" {notified} applicant(s) were notified about the change."
        messages.success(self.request, text)
        return response


class LeadEventDeleteView(ClubLeadRequiredMixin, ManagedEventMixin, DeleteView):
    """Delete an event, or cancel it if students already applied.

    * Past and completed events are never deleted: they are the archive.
    * An event nobody applied to is removed completely.
    * An event with applications is set to ``cancelled`` instead, so students
      keep a record and get a notification.
    """

    template_name = "events/lead/event_confirm_delete.html"
    context_object_name = "event"
    blocked_action = "deleted"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["has_applications"] = self.object.applications.exists()
        context["active_applicants"] = self.object.applications.filter(
            status__in=ACTIVE_APPLICATION_STATUSES
        ).count()
        return context

    def form_valid(self, form):
        event = self.object
        title = event.title
        with transaction.atomic():
            if event.applications.exists():
                event.status = Event.Status.CANCELLED
                event.save(update_fields=["status", "updated_at"])
                notified = notify_applicants(event, f"“{title}” has been cancelled by the club.")
                messages.success(
                    self.request,
                    f"“{title}” had applications, so it was cancelled instead of deleted. "
                    f"{notified} applicant(s) were notified.",
                )
            else:
                event.delete()
                messages.success(self.request, f"“{title}” is deleted.")
        return HttpResponseRedirect(self.get_success_url())
