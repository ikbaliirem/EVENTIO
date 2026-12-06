from django.urls import path

from . import lead_views, views

app_name = "events"

urlpatterns = [
    # Student: browse upcoming events
    path("events/", views.UpcomingEventListView.as_view(), name="upcoming_list"),
    # Club lead: manage the club's events
    path("club/events/", lead_views.LeadEventListView.as_view(), name="lead_event_list"),
    path("club/events/new/", lead_views.LeadEventCreateView.as_view(), name="lead_event_create"),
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