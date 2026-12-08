from django.contrib import admin

from accounts.models import User


class CampusAdminSite(admin.AdminSite):
    site_header = "مدیریت رویدادهای دانشگاه"
    site_title = "مدیر سامانه"
    index_title = "مدیریت سامانه"

    def has_permission(self, request):
        return (
            super().has_permission(request)
            and request.user.role == User.Role.ADMIN
        )
