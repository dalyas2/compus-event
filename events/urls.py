from django.urls import path

from . import views

urlpatterns = [
    path("", views.event_list, name="event_list"),
    path("my/", views.my_events, name="my_events"),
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
