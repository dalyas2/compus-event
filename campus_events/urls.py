"""URL configuration for the Campus Events project."""
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.generic import RedirectView, TemplateView

from events.sitemaps import sitemaps
from events.views import home

urlpatterns = [
    path("", home, name="home"),
    path("management/", include("accounts.admin_urls")),
    path(
        "admin/",
        RedirectView.as_view(
            pattern_name="management_dashboard",
            permanent=False,
        ),
    ),
    path("accounts/", include("accounts.urls")),
    path("events/", include("events.urls")),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap"),
    path(
        "robots.txt",
        TemplateView.as_view(template_name="robots.txt", content_type="text/plain"),
    ),
]
