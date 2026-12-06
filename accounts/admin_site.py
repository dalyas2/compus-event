from django.contrib import admin

from accounts.models import User


class CampusAdminSite(admin.AdminSite):
    site_header = "Campus Events administration"

    def has_permission(self, request):
        return (
            super().has_permission(request)
            and request.user.role == User.Role.ADMIN
        )
