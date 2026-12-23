from django.urls import path

from . import views

urlpatterns = [
    path("", views.event_list, name="event_list"),
    path("my/", views.my_events, name="my_events"),
    path("calendar/", views.event_calendar, name="event_calendar"),
    path("saved/", views.saved_events, name="saved_events"),
    path("notifications/", views.notifications_view, name="notifications"),
    path(
        "checkin/<uuid:ticket_code>/",
        views.check_in_ticket_view,
        name="check_in_ticket",
    ),
    path("create/", views.create_event_view, name="create_event"),
    path(
        "<int:event_id>/edit/",
        views.edit_event_view,
        name="edit_event",
    ),
    path(
        "<int:event_id>/cancel-event/",
        views.cancel_event_view,
        name="cancel_event",
    ),
    path(
        "<int:event_id>/attendees/",
        views.attendees_view,
        name="event_attendees",
    ),
    path(
        "<int:event_id>/attendees.csv",
        views.attendees_csv_view,
        name="event_attendees_csv",
    ),
    path("<int:event_id>/announce/", views.announce_view, name="event_announce"),
    path("<int:event_id>/checkin/", views.check_in_view, name="event_check_in"),
    path("<int:event_id>/ticket/", views.ticket_view, name="event_ticket"),
    path("<int:event_id>/event.ics", views.event_ics_view, name="event_ics"),
    path("<int:event_id>/save/", views.toggle_saved_view, name="toggle_saved_event"),
    path("<int:event_id>/feedback/", views.feedback_view, name="event_feedback"),
    path("<int:event_id>/", views.event_detail, name="event_detail"),
    path(
        "<int:event_id>/register/",
        views.register_for_event_view,
        name="register_for_event",
    ),
    path(
        "<int:event_id>/cancel/",
        views.cancel_registration_view,
        name="cancel_registration",
    ),
]