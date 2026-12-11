from django import forms
from django.utils import timezone

from .models import Application, Club, Event
from .permissions import lead_clubs

DATETIME_LOCAL_FORMAT = "%Y-%m-%dT%H:%M"


class DateTimeLocalInput(forms.DateTimeInput):
    """Native date-time picker (works on mobile browsers too)."""

    input_type = "datetime-local"

    def __init__(self, **kwargs):
        kwargs.setdefault("format", DATETIME_LOCAL_FORMAT)
        super().__init__(**kwargs)


class MinuteDateTimeField(forms.DateTimeField):
    """The picker has minute precision, so compare values at minute precision.

    Without this, an event saved with seconds (e.g. from the admin) would look
    "changed" on every edit and applicants would get pointless notifications.
    """

    def has_changed(self, initial, data):
        try:
            data = self.to_python(data)
        except forms.ValidationError:
            return True
        initial = self.to_python(initial) if isinstance(initial, str) else initial
        if initial is None or data is None:
            return initial != data
        return initial.replace(second=0, microsecond=0) != data.replace(second=0, microsecond=0)


class EventForm(forms.ModelForm):
    """Create / edit form used by club leads.

    Rules:
    * A lead can only pick one of the clubs they lead.
    * The event must end after it starts.
    * A new event (or a moved start time) cannot be in the past.
    * Capacity is at least 1 and never below the number of approved participants.
    * A lead can save as draft or publish. Cancelling is done through delete,
      and ``completed`` is the archive state, so neither is offered here.
    * Once students have applied, the event cannot go back to draft (it would
      disappear for people who already applied).
    """

    STATUS_CHOICES = [
        (Event.Status.DRAFT, "Draft (only visible to club leads)"),
        (Event.Status.PUBLISHED, "Published (students can see and apply)"),
    ]

    status = forms.ChoiceField(choices=STATUS_CHOICES, initial=Event.Status.PUBLISHED)
    capacity = forms.IntegerField(min_value=1, max_value=100000)

    class Meta:
        model = Event
        fields = [
            "club",
            "title",
            "description",
            "location",
            "start_at",
            "end_at",
            "capacity",
            "status",
        ]
        field_classes = {
            "start_at": MinuteDateTimeField,
            "end_at": MinuteDateTimeField,
        }
        widgets = {
            "description": forms.Textarea(attrs={"rows": 5}),
            "start_at": DateTimeLocalInput(),
            "end_at": DateTimeLocalInput(),
        }
        labels = {
            "start_at": "Starts at",
            "end_at": "Ends at",
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.is_edit = self.instance.pk is not None

        if self.is_edit:
            # An event stays with the club that created it.
            del self.fields["club"]
        else:
            clubs = lead_clubs(user)
            self.fields["club"].queryset = clubs
            self.fields["club"].empty_label = None
            if clubs.count() == 1:
                self.fields["club"].initial = clubs.first()
                self.fields["club"].widget = forms.HiddenInput()

        self.fields["title"].widget.attrs["placeholder"] = "e.g. Intro to Django workshop"
        self.fields["location"].widget.attrs["placeholder"] = "e.g. Building B, Room 204"
        self.fields["location"].required = True

    # ---- field checks -------------------------------------------------

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if not title:
            raise forms.ValidationError("Title cannot be empty.")
        return title

    def clean_location(self):
        return self.cleaned_data["location"].strip()

    def clean_start_at(self):
        start_at = self.cleaned_data["start_at"]
        start_changed = not self.is_edit or "start_at" in self.changed_data
        if start_changed and start_at < timezone.now():
            raise forms.ValidationError("The event cannot start in the past.")
        return start_at

    def clean_capacity(self):
        capacity = self.cleaned_data["capacity"]
        if self.is_edit:
            approved = self.instance.applications.filter(
                status=Application.Status.APPROVED
            ).count()
            if capacity < approved:
                raise forms.ValidationError(
                    f"{approved} students are already approved. "
                    f"Capacity cannot be lower than {approved}."
                )
        return capacity

    def clean_status(self):
        status = self.cleaned_data["status"]
        if (
            self.is_edit
            and status == Event.Status.DRAFT
            and self.instance.status != Event.Status.DRAFT
            and self.instance.applications.exists()
        ):
            raise forms.ValidationError(
                "Students have already applied, so this event cannot go back to draft."
            )
        return status

    def clean(self):
        cleaned = super().clean()
        start_at = cleaned.get("start_at")
        end_at = cleaned.get("end_at")
        if start_at and end_at and end_at <= start_at:
            self.add_error("end_at", "The event must end after it starts.")
        return cleaned


class ClubDescriptionForm(forms.ModelForm):
    """Only the club description is editable from the public profile page."""

    class Meta:
        model = Club
        fields = ["description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 7})}
        labels = {"description": "Club description"}

    def clean_description(self):
        return self.cleaned_data["description"].strip()


class ApplicationReviewForm(forms.ModelForm):
    """A club lead's decision and optional reason for a pending application."""

    status = forms.ChoiceField(
        choices=(
            (Application.Status.APPROVED, "Approve"),
            (Application.Status.REJECTED, "Reject"),
        ),
        label="Decision",
    )
    rejection_reason = forms.CharField(
        max_length=255,
        required=False,
        label="Rejection reason (optional)",
    )

    class Meta:
        model = Application
        fields = ["status", "rejection_reason"]

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("status") != Application.Status.REJECTED:
            cleaned["rejection_reason"] = ""
        return cleaned


class StudentEventFilterForm(forms.Form):
    """US7: filter the upcoming events list by club and date range (GET form)."""

    club = forms.ModelChoiceField(
        queryset=Club.objects.none(),
        required=False,
        empty_label="All clubs",
    )
    date_from = forms.DateField(
        required=False,
        label="From",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )
    date_to = forms.DateField(
        required=False,
        label="To",
        widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["club"].queryset = Club.objects.order_by("name")

    def clean(self):
        cleaned = super().clean()
        date_from = cleaned.get("date_from")
        date_to = cleaned.get("date_to")
        if date_from and date_to and date_to < date_from:
            self.add_error("date_to", "The end date must be on or after the start date.")
        return cleaned
