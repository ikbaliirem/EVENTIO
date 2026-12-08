"""Club lead application review screens and actions."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import ListView

from .emails import send_application_decision_email
from .forms import ApplicationReviewForm
from .models import Application, Event, Notification
from .permissions import ClubLeadRequiredMixin, events_managed_by


class LeadApplicationListView(ClubLeadRequiredMixin, ListView):
    """List applications for one event owned by a club the user leads."""

    template_name = "events/lead/application_list.html"
    context_object_name = "applications"

    def get_queryset(self):
        self.event = get_object_or_404(
            events_managed_by(self.request.user).select_related("club"),
            pk=self.kwargs["event_pk"],
        )
        return self.event.applications.select_related("student", "reviewed_by").order_by(
            "-created_at"
        )

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["event"] = self.event
        context["approved_count"] = self.event.applications.filter(
            status=Application.Status.APPROVED
        ).count()
        return context


class LeadApplicationReviewView(ClubLeadRequiredMixin, View):
    """Approve or reject a pending application without exceeding capacity."""

    def post(self, request, *args, **kwargs):
        event_pk = kwargs["event_pk"]
        application_pk = kwargs["application_pk"]

        with transaction.atomic():
            # Every approval for an event locks the same row, so concurrent
            # decisions cannot both consume its final seat.
            event = get_object_or_404(
                events_managed_by(request.user).select_for_update(),
                pk=event_pk,
            )
            application = get_object_or_404(
                Application.objects.select_for_update().filter(event=event),
                pk=application_pk,
            )

            if application.status != Application.Status.PENDING:
                messages.error(request, "This application has already been reviewed.")
                return redirect("events:lead_application_list", event_pk=event.pk)

            form = ApplicationReviewForm(request.POST, instance=application)
            if not form.is_valid():
                messages.error(request, "Choose a valid decision and check the rejection reason.")
                return redirect("events:lead_application_list", event_pk=event.pk)

            decision = form.cleaned_data["status"]
            if decision == Application.Status.APPROVED:
                approved_count = event.applications.filter(
                    status=Application.Status.APPROVED
                ).count()
                if approved_count >= event.capacity:
                    messages.error(request, "This event is full; the application remains pending.")
                    return redirect("events:lead_application_list", event_pk=event.pk)

            application = form.save(commit=False)
            application.reviewed_by = request.user
            application.save(
                update_fields=("status", "rejection_reason", "reviewed_by", "updated_at")
            )

            if decision == Application.Status.APPROVED:
                notice = f"Your application for “{event.title}” has been approved."
                messages.success(request, "Application approved.")
            else:
                notice = f"Your application for “{event.title}” was rejected."
                if application.rejection_reason:
                    notice += f" Reason: {application.rejection_reason}"
                messages.success(request, "Application rejected.")

            Notification.objects.create(
                recipient=application.student,
                application=application,
                message=notice[:255],
            )

            # US9: e-mail the student only after the decision is really saved.
            events_url = request.build_absolute_uri(reverse("events:student_event_list"))
            transaction.on_commit(
                lambda: send_application_decision_email(application, events_url)
            )

        return redirect("events:lead_application_list", event_pk=event.pk)
