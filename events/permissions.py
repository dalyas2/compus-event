from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.shortcuts import render


def role_required(*roles):
    """Restrict a function view to authenticated users with one of the given roles."""
    def decorator(view_func):
        @wraps(view_func)
        def wrapped_view(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(
                    request.get_full_path(),
                    login_url=settings.LOGIN_URL,
                )
            if getattr(request.user, "role", None) not in roles:
                return render(
                    request,
                    "403.html",
                    {
                        "error_message": (
                            "You do not have permission to access this page."
                        ),
                    },
                    status=403,
                )
            return view_func(request, *args, **kwargs)

        return wrapped_view

    return decorator
