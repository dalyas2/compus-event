from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User
from .services import grant_organizer_role, set_user_role


@admin.action(description="Grant Organizer role to selected students")
def grant_organizer_role_action(modeladmin, request, queryset):
    updated_count = grant_organizer_role(queryset)
    modeladmin.message_user(
        request,
        f"Organizer role granted to {updated_count} student(s).",
    )


@admin.register(User)
class CampusUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "organizer_requested", "is_active")
    list_filter = ("role", "organizer_requested")
    search_fields = ("username", "email")
    actions = (grant_organizer_role_action,)
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email")}),
        (
            "Permissions",
            {"fields": ("is_active", "is_superuser", "groups", "user_permissions")},
        ),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
        ("Campus role", {"fields": ("role",)}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Campus role", {"fields": ("role",)}),
    )

    def save_model(self, request, obj, form, change):
        set_user_role(obj, obj.role)
