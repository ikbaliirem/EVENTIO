from django.urls import path

from . import lead_views
from . import club_views
from . import application_views
from . import student_views

app_name = "events"

urlpatterns = [
    # Club profiles
    path("clubs/<int:pk>/", club_views.ClubProfileView.as_view(), name="club_profile"),
    path(
        "clubs/<int:pk>/edit/",
        club_views.ClubDescriptionUpdateView.as_view(),
        name="club_profile_edit",
    ),
    # Student: browse published events and apply
    path("events/", student_views.StudentEventListView.as_view(), name="student_event_list"),
    path(
        "events/<int:pk>/apply/",
        student_views.StudentEventApplyView.as_view(),
        name="student_event_apply",
    ),
    path("my-applications/", student_views.StudentApplicationListView.as_view(), name="student_application_list"),
    path(
        "notifications/",
        student_views.StudentNotificationListView.as_view(),
        name="student_notification_list",
    ),
    path(
        "applications/<int:pk>/cancel/",
        student_views.StudentApplicationCancelView.as_view(),
        name="student_application_cancel",
    ),
    # Club lead: manage the club's events
    path("club/events/", lead_views.LeadEventListView.as_view(), name="lead_event_list"),
    path("club/events/new/", lead_views.LeadEventCreateView.as_view(), name="lead_event_create"),
    path(
        "club/events/<int:event_pk>/applications/",
        application_views.LeadApplicationListView.as_view(),
        name="lead_application_list",
    ),
    path(
        "club/events/<int:event_pk>/applications/<int:application_pk>/review/",
        application_views.LeadApplicationReviewView.as_view(),
        name="lead_application_review",
    ),
    path(
        "club/events/<int:pk>/edit/",
        lead_views.LeadEventUpdateView.as_view(),
        name="lead_event_edit",
    ),
    path(
        "club/events/<int:pk>/delete/",
        lead_views.LeadEventDeleteView.as_view(),
        name="lead_event_delete",
    ),
]
