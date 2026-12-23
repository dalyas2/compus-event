from django.contrib import messages
from django.contrib.auth.views import PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q, Value
from django.db.models.functions import Concat
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views.generic import CreateView
from django.views.decorators.http import require_POST

from accounts.forms import AdminUserForm
from accounts.models import User
from accounts.services import (
    AdminUserUpdateError,
    decide_organizer_request,
    pending_organizer_requests,
    request_organizer_role,
    update_user_as_admin,
)
from events.forms import EventForm
from events.models import Event
from events.permissions import role_required
from events.services.event_service import (
    cancel_event as cancel_event_service,
    delete_event as delete_event_service,
    update_event,
)
from events.services.exceptions import (
    BusinessRuleError,
    EventHasRegistrationsError,
    EventNotFoundError,
)
from events.services.queries import (
    get_admin_event,
    get_admin_events,
    get_admin_overview,
)

from .forms import ProfileForm, SignUpForm, StyledPasswordChangeForm


class SignUpView(SuccessMessageMixin, CreateView):
    form_class = SignUpForm
    template_name = "accounts/signup.html"
    success_url = reverse_lazy("login")
    success_message = "حساب شما ساخته شد. حالا وارد شوید."


class PasswordChange(SuccessMessageMixin, PasswordChangeView):
    form_class = StyledPasswordChangeForm
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("profile")
    success_message = "گذرواژه شما تغییر کرد."


@login_required
def profile(request):
    """Show and update the signed-in user's own details."""
    # A separate instance keeps invalid input out of request.user in the navbar.
    form = ProfileForm(
        request.POST or None,
        instance=User.objects.get(pk=request.user.pk),
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "مشخصات شما ذخیره شد.")
        return redirect("profile")
    return render(request, "accounts/profile.html", {"form": form})


@login_required
@require_POST
def request_organizer(request):
    try:
        request_organizer_role(request.user)
    except AdminUserUpdateError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "درخواست شما ثبت شد و مدیر سامانه آن را بررسی می‌کند.")
    return redirect("profile")


@role_required(User.Role.ADMIN)
def management_dashboard(request):
    """Render summary statistics for the custom admin dashboard."""
    users = User.objects.all()
    events = Event.objects.all()
    context = {
        "total_users": users.count(),
        "student_count": users.filter(role=User.Role.STUDENT).count(),
        "organizer_count": users.filter(role=User.Role.ORGANIZER).count(),
        "admin_count": users.filter(role=User.Role.ADMIN).count(),
        "total_events": events.count(),
        "published_events": events.filter(is_cancelled=False).count(),
        "cancelled_events": events.filter(is_cancelled=True).count(),
        "pending_requests": pending_organizer_requests().count(),
        **get_admin_overview(),
    }
    return render(request, "admin_dashboard/dashboard.html", context)


@role_required(User.Role.ADMIN)
def management_users(request):
    """Search, filter, and paginate accounts for administrators."""
    search = request.GET.get("q", "").strip()
    role = request.GET.get("role", "")
    users = User.objects.annotate(
        full_name=Concat("first_name", Value(" "), "last_name"),
    ).order_by("username")
    if search:
        users = users.filter(
            Q(full_name__icontains=search)
            | Q(username__icontains=search)
            | Q(email__icontains=search)
        )
    if role in User.Role.values:
        users = users.filter(role=role)

    page_obj = Paginator(users, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "admin_dashboard/users.html",
        {
            "page_obj": page_obj,
            "search": search,
            "selected_role": role if role in User.Role.values else "",
            "roles": User.Role.choices,
        },
    )


@role_required(User.Role.ADMIN)
def management_user_detail(request, user_id):
    """Display an account and apply guarded role or activation changes."""
    user = get_object_or_404(User, pk=user_id)
    form = AdminUserForm(request.POST or None, instance=user)
    if request.method == "POST" and form.is_valid():
        try:
            update_user_as_admin(
                request.user,
                user.pk,
                form.cleaned_data["role"],
                form.cleaned_data["is_active"],
            )
        except AdminUserUpdateError as error:
            form.add_error(None, str(error))
            messages.error(request, str(error))
        except User.DoesNotExist:
            raise Http404
        else:
            messages.success(request, "تغییرات کاربر ذخیره شد.")
            return redirect("management_user_detail", user_id=user.pk)

    return render(
        request,
        "admin_dashboard/user_detail.html",
        {"managed_user": user, "form": form},
    )


@role_required(User.Role.ADMIN)
def management_requests(request):
    """List organizer requests on GET; approve or reject one on POST."""
    if request.method == "POST":
        user_id = request.POST.get("user_id", "")
        decision = request.POST.get("decision")
        if not user_id.isdecimal() or decision not in ("approve", "reject"):
            messages.error(request, "درخواست معتبر نیست.")
            return redirect("management_requests")
        try:
            user = decide_organizer_request(
                request.user,
                int(user_id),
                approve=decision == "approve",
            )
        except AdminUserUpdateError as error:
            messages.error(request, str(error))
        else:
            result = "تأیید" if decision == "approve" else "رد"
            messages.success(request, f"درخواست {user.username} {result} شد.")
        return redirect("management_requests")
    return render(
        request,
        "admin_dashboard/requests.html",
        {"requests": pending_organizer_requests()},
    )


@role_required(User.Role.ADMIN)
def management_events(request):
    """Search, filter, and paginate all events for administrators."""
    search = request.GET.get("q", "").strip()
    category = request.GET.get("category", "")
    status = request.GET.get("status", "")
    events = get_admin_events(
        request.user,
        search=search or None,
        category=category,
        status=status,
    )
    page_obj = Paginator(events, 20).get_page(request.GET.get("page"))
    return render(
        request,
        "admin_dashboard/events.html",
        {
            "page_obj": page_obj,
            "search": search,
            "selected_category": category,
            "selected_status": status,
            "categories": Event.Category.choices,
        },
    )


@role_required(User.Role.ADMIN)
def management_event_detail(request, event_id):
    """Display event and organizer details to administrators."""
    try:
        event = get_admin_event(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    has_registrations = event.registrations.exists()
    return render(
        request,
        "admin_dashboard/event_detail.html",
        {"event": event, "has_registrations": has_registrations},
    )


@role_required(User.Role.ADMIN)
def management_event_edit(request, event_id):
    """Update an event through the event service, preserving R3 and R6."""
    try:
        event = get_admin_event(request.user, event_id)
    except EventNotFoundError:
        raise Http404

    form = EventForm(request.POST or None, instance=event)
    if request.method == "POST" and form.is_valid():
        try:
            updated_event = update_event(
                request.user,
                event_id,
                **form.cleaned_data,
            )
        except EventNotFoundError:
            raise Http404
        except BusinessRuleError as error:
            form.add_error(None, str(error))
            messages.error(request, str(error))
        else:
            messages.success(request, "رویداد با موفقیت ویرایش شد.")
            return redirect(
                "management_event_detail",
                event_id=updated_event.pk,
            )
    return render(
        request,
        "admin_dashboard/event_edit.html",
        {"event": event, "form": form},
    )


@role_required(User.Role.ADMIN)
@require_POST
def management_event_cancel(request, event_id):
    """Cancel an event through the event service, preserving R7 records."""
    try:
        cancel_event_service(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except BusinessRuleError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "رویداد لغو شد و به ثبت‌نام‌شدگان خبر داده شد.")
    return redirect("management_event_detail", event_id=event_id)


@role_required(User.Role.ADMIN)
@require_POST
def management_event_delete(request, event_id):
    """Delete an unregistered event through the event service."""
    if request.POST.get("confirm_delete") != "yes":
        messages.error(request, "برای حذف رویداد، تأیید حذف را انتخاب کنید.")
        return redirect("management_event_detail", event_id=event_id)

    try:
        delete_event_service(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except EventHasRegistrationsError as error:
        messages.error(request, str(error))
        return redirect("management_event_detail", event_id=event_id)
    else:
        messages.success(request, "رویداد با موفقیت حذف شد.")
        return redirect("management_events")
