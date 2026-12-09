"""Student event browsing and applications."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views import View
from django.views.generic import ListView

from .models import Application, Event, User


class StudentRequiredMixin(LoginRequiredMixin):
    """Only authenticated student accounts can browse or apply."""

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if request.user.role != User.Role.STUDENT:
            raise PermissionDenied("Only students can apply for events.")
        return super().dispatch(request, *args, **kwargs)


class StudentEventListView(StudentRequiredMixin, ListView):
    """Upcoming published events with each student's application state."""

    model = Event
    template_name = "events/student/event_list.html"
    context_object_name = "events"
    paginate_by = 20

    def get_queryset(self):
        return (
            Event.objects.filter(
                status=Event.Status.PUBLISHED,
                start_at__gt=timezone.now(),
            )
            .select_related("club")
            .annotate(
                approved_total=Count(
                    "applications",
                    filter=Q(applications__status=Application.Status.APPROVED),
                )
            )
            .order_by("start_at")
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        events = list(context["events"])
        application_states = dict(
            Application.objects.filter(
                student=self.request.user,
                event_id__in=[event.pk for event in events],
            ).values_list("event_id", "status")
        )
        for event in events:
            event.my_application_status = application_states.get(event.pk)
            event.is_full = event.approved_total >= event.capacity
            event.places_left = max(event.capacity - event.approved_total, 0)
        context["events"] = events
        return context


class StudentEventApplyView(StudentRequiredMixin, View):
    """Create one pending application when the event still has approved seats."""

    def post(self, request, *args, **kwargs):
        with transaction.atomic():
            event = get_object_or_404(
                Event.objects.select_for_update(),
                pk=kwargs["pk"],
            )

            if event.status != Event.Status.PUBLISHED or event.start_at <= timezone.now():
                messages.error(request, "Applications are closed for this event.")
                return redirect("events:student_event_list")

            if Application.objects.filter(event=event, student=request.user).exists():
                messages.info(request, "You have already applied to this event.")
                return redirect("events:student_event_list")

            approved_total = Application.objects.filter(
                event=event,
                status=Application.Status.APPROVED,
            ).count()
            if approved_total >= event.capacity:
                messages.error(request, "This event is full; applications are closed.")
                return redirect("events:student_event_list")

            try:
                # Keep the database uniqueness constraint as the final guard
                # if the same student submits twice at nearly the same time.
                with transaction.atomic():
                    Application.objects.create(
                        event=event,
                        student=request.user,
                        status=Application.Status.PENDING,
                    )
            except IntegrityError:
                messages.info(request, "You have already applied to this event.")
                return redirect("events:student_event_list")

        messages.success(request, "Your application was submitted and is pending review.")
        return redirect("events:student_event_list")
