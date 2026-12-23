from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from events.services.queries import list_events


class PageSitemap(Sitemap):
    def items(self):
        return ["home", "event_list", "event_calendar"]

    def location(self, item):
        return reverse(item)


class EventSitemap(Sitemap):
    def items(self):
        return list_events()

    def location(self, item):
        return reverse("event_detail", kwargs={"event_id": item.pk})


sitemaps = {"pages": PageSitemap, "events": EventSitemap}
