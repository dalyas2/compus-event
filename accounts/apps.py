from django.contrib.admin.apps import AdminConfig
from django.apps import AppConfig


class AccountsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'accounts'
    verbose_name = "حساب‌های کاربری"


class CampusAdminConfig(AdminConfig):
    default_site = "accounts.admin_site.CampusAdminSite"
