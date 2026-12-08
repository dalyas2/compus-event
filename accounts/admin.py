from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User
from .services import grant_organizer_role, set_user_role


@admin.action(description="اعطای نقش برگزارکننده به دانشجویان انتخاب‌شده")
def grant_organizer_role_action(modeladmin, request, queryset):
    updated_count = grant_organizer_role(queryset)
    modeladmin.message_user(
        request,
        f"نقش برگزارکننده به {updated_count} دانشجو اعطا شد.",
    )


@admin.register(User)
class CampusUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "organizer_requested", "is_active")
    list_filter = ("role", "organizer_requested")
    search_fields = ("username", "email")
    actions = (grant_organizer_role_action,)
    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("اطلاعات فردی", {"fields": ("first_name", "last_name", "email")}),
        (
            "دسترسی‌ها",
            {"fields": ("is_active", "is_superuser", "groups", "user_permissions")},
        ),
        ("تاریخ‌ها", {"fields": ("last_login", "date_joined")}),
        ("نقش و درخواست", {"fields": ("role", "organizer_requested")}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ("نقش و درخواست", {"fields": ("role", "organizer_requested")}),
    )

    def save_model(self, request, obj, form, change):
        set_user_role(obj, obj.role)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        formfield = super().formfield_for_dbfield(db_field, request, **kwargs)
        if formfield is not None and db_field.name in {
            "username",
            "email",
            "password",
            "password1",
            "password2",
        }:
            formfield.widget.attrs["dir"] = "ltr"
        return formfield
