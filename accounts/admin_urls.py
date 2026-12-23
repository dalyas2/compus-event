from django.urls import path

from accounts import views

urlpatterns = [
    path("", views.management_dashboard, name="management_dashboard"),
    path("users/", views.management_users, name="management_users"),
    path(
        "users/<int:user_id>/",
        views.management_user_detail,
        name="management_user_detail",
    ),
    path("requests/", views.management_requests, name="management_requests"),
    path("events/", views.management_events, name="management_events"),
    path(
        "events/<int:event_id>/",
        views.management_event_detail,
        name="management_event_detail",
    ),
    path(
        "events/<int:event_id>/edit/",
        views.management_event_edit,
        name="management_event_edit",
    ),
    path(
        "events/<int:event_id>/cancel/",
        views.management_event_cancel,
        name="management_event_cancel",
    ),
    path(
        "events/<int:event_id>/delete/",
        views.management_event_delete,
        name="management_event_delete",
    ),
]
