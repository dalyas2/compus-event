from django.contrib import admin

from .models import Event, Registration


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "start_time", "organizer", "capacity")
    list_filter = ("category", "is_cancelled")
    search_fields = ("title", "location")
    readonly_fields = (
        "title",
        "description",
        "category",
        "start_time",
        "end_time",
        "location",
        "capacity",
        "organizer",
        "is_cancelled",
        "created_at",
    )
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Registration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("user", "event", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("user__username", "event__title")
    readonly_fields = ("user", "event", "status", "created_at")
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
