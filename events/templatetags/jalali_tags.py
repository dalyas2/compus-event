from django import template
from django.templatetags.static import static

from events import jalali
from events.models import Event

register = template.Library()


@register.filter
def jdate(value):
    return jalali.format_jalali_date(value) if value else ""


@register.filter
def jdatetime(value):
    return jalali.format_jalali(value) if value else ""


@register.filter
def jtime(value):
    return jalali.format_time(value) if value else ""


@register.filter
def fa(value):
    return "" if value is None else jalali.fa_digits(value)


@register.filter
def days_until(value):
    return jalali.days_until_label(value) if value else ""


CATEGORY_COVERS = {
    Event.Category.WORKSHOP: "workshop",
    Event.Category.SEMINAR: "seminar",
    Event.Category.COMPETITION: "competition",
    Event.Category.SCIENTIFIC_VISIT: "visit",
    Event.Category.OTHER: "other",
}


@register.filter
def cover(event):
    """Return the event's cover: its category's pattern in one of three crops."""
    return static(f"img/covers/{CATEGORY_COVERS[event.category]}-{event.pk % 3 + 1}.svg")


@register.filter
def category_cover(category):
    return static(f"img/covers/{CATEGORY_COVERS[category]}-1.svg")


@register.simple_tag
def jrange(start, end):
    return jalali.format_range(start, end)


@register.inclusion_tag("events/_date_leaf.html")
def date_leaf(value, css_class=""):
    day = jalali.to_jalali(value)
    return {
        "weekday": jalali.weekday_name(day),
        "day": jalali.fa_digits(day.day),
        "month": jalali.month_name(day),
        "css_class": css_class,
    }
