"""Student event browsing and applications."""

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import ListView

from .forms import StudentEventFilterForm
from .models import Application, Event, Notification, User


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
        events = Event.objects.filter(
            status=Event.Status.PUBLISHED,
            start_at__gt=timezone.now(),
        )

        # US7: optional filters; they combine with each other (AND).
        self.filter_form = StudentEventFilterForm(self.request.GET or None)
        if self.filter_form.is_bound and self.filter_form.is_valid():
            data = self.filter_form.cleaned_data
            if data["club"]:
                events = events.filter(club=data["club"])
            if data["date_from"]:
                events = events.filter(start_at__date__gte=data["date_from"])
            if data["date_to"]:
                events = events.filter(start_at__date__lte=data["date_to"])

        return (
            events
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
        application_rows = (
            Application.objects.filter(
                student=self.request.user,
                event_id__in=[event.pk for event in events],
            )
            .order_by("-created_at", "-pk")
            .values_list("event_id", "status", "pk")
        )
        latest_applications = {}
        for event_id, status, application_id in application_rows:
            latest_applications.setdefault(event_id, (status, application_id))
        for event in events:
            application = latest_applications.get(event.pk)
            event.my_application_status = (
                application[0]
                if application and application[0] != Application.Status.CANCELLED
                else None
            )
            event.my_application_id = (
                application[1]
                if application
                and application[0]
                in (Application.Status.PENDING, Application.Status.APPROVED)
                else None
            )
            event.is_full = event.approved_total >= event.capacity
            event.places_left = max(event.capacity - event.approved_total, 0)
        context["events"] = events
        context["filter_form"] = self.filter_form
        context["filters_active"] = any(
            self.request.GET.get(name) for name in ("club", "date_from", "date_to")
        )
        query = self.request.GET.copy()
        query.pop("page", None)
        context["filter_query"] = query.urlencode()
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

            if Application.objects.filter(event=event, student=request.user).exclude(
                status=Application.Status.CANCELLED
            ).exists():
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


class StudentApplicationListView(StudentRequiredMixin, ListView):
    """All applications submitted by the signed-in student."""

    model = Application
    template_name = "events/student/application_list.html"
    context_object_name = "applications"
    paginate_by = 20

    def get_queryset(self):
        return (
            Application.objects.filter(student=self.request.user)
            .select_related("event", "event__club")
            .order_by("-created_at")
        )


class StudentNotificationListView(StudentRequiredMixin, ListView):
    """Show only the signed-in student's notifications, newest first."""

    model = Notification
    template_name = "events/student/notification_list.html"
    context_object_name = "notifications"
    paginate_by = 20

    def get_queryset(self):
        return (
            Notification.objects.filter(recipient=self.request.user)
            .select_related(
                "application__event__club",
                "announcement__club",
                "announcement__event",
            )
            .order_by("-sent_at", "-pk")
        )


class StudentApplicationCancelView(StudentRequiredMixin, View):
    """Cancel the current student's pending or approved application."""

    def post(self, request, *args, **kwargs):
        application_ref = get_object_or_404(
            Application.objects.filter(student=request.user),
            pk=kwargs["pk"],
        )
        return_to = request.POST.get("return_to")
        redirect_name = (
            "events:student_event_list"
            if return_to == "events"
            else "events:student_application_list"
        )

        with transaction.atomic():
            # Use the event lock shared with application approval so cancelling
            # an approved place cannot race with another approval.
            event = get_object_or_404(
                Event.objects.select_for_update(),
                pk=application_ref.event_id,
            )
            application = get_object_or_404(
                Application.objects.select_for_update().filter(
                    event=event,
                    student=request.user,
                ),
                pk=application_ref.pk,
            )
            if event.status == Event.Status.CANCELLED:
                messages.error(request, "This event was cancelled by the club, so there is nothing to cancel.")
            elif application.status not in (Application.Status.PENDING, Application.Status.APPROVED):
                messages.error(request, "Only pending or approved applications can be cancelled.")
            else:
                application.status = Application.Status.CANCELLED
                application.save(update_fields=("status", "updated_at"))
                messages.success(
                    request,
                    "Your application was cancelled. You can apply again if there is capacity.",
                )

        return redirect(reverse(redirect_name))
