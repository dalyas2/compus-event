from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from accounts.models import User
from events.forms import EventForm
from events.permissions import role_required
from events.services.exceptions import (
    BusinessRuleError,
    EventHasRegistrationsError,
    EventNotFoundError,
    PermissionDeniedError,
)
from events.services.queries import (
    get_event_categories,
    get_event_detail_data,
    get_attendees,
    get_organizer_event,
    get_organizer_events,
    get_student_registrations,
    list_upcoming_events,
)
from events.services.event_service import (
    cancel_event as cancel_event_service,
    create_event,
    delete_event as delete_event_service,
    update_event,
)
from events.services.registration_service import (
    cancel_registration as cancel_registration_service,
    get_registration_state,
    register_for_event as register_for_event_service,
)


def event_list(request):
    search = request.GET.get("search", "").strip()
    category = request.GET.get("category", "").strip()
    events = list_upcoming_events(
        search=search or None,
        category=category or None,
    )
    page_obj = Paginator(events, 6).get_page(request.GET.get("page"))
    query_params = request.GET.copy()
    query_params.pop("page", None)
    context = {
        "events": page_obj,
        "page_obj": page_obj,
        "categories": get_event_categories(),
        "search": search,
        "selected_category": category,
        "query_params": query_params.urlencode(),
    }
    return render(request, "events/event_list.html", context)


def event_detail(request, event_id):
    try:
        context = get_event_detail_data(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    return render(request, "events/event_detail.html", context)


@role_required(User.Role.STUDENT, User.Role.ORGANIZER)
def my_events(request):
    if request.user.role == User.Role.STUDENT:
        registrations = [
            {
                "registration": registration,
                "state": get_registration_state(request.user, registration.event),
            }
            for registration in get_student_registrations(request.user)
        ]
        return render(
            request,
            "events/my_events.html",
            {"registrations": registrations},
        )
    return render(
        request,
        "events/organizer_events.html",
        {"events": get_organizer_events(request.user)},
    )


@role_required(User.Role.STUDENT)
@require_POST
def register_for_event_view(request, event_id):
    try:
        register_for_event_service(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except BusinessRuleError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "ثبت‌نام شما برای این رویداد انجام شد.")
    return redirect("event_detail", event_id=event_id)


@role_required(User.Role.STUDENT)
@require_POST
def cancel_registration_view(request, event_id):
    try:
        cancel_registration_service(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except BusinessRuleError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "ثبت‌نام شما لغو شد.")
    return redirect("event_detail", event_id=event_id)


@role_required(User.Role.ORGANIZER)
def create_event_view(request):
    form = EventForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            event = create_event(request.user, **form.cleaned_data)
        except BusinessRuleError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "رویداد شما ایجاد شد.")
            return redirect("event_detail", event_id=event.pk)
    return render(request, "events/event_form.html", {"form": form})


@role_required(User.Role.ORGANIZER)
def edit_event_view(request, event_id):
    try:
        event = get_organizer_event(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except PermissionDeniedError as error:
        return render(
            request,
            "403.html",
            {"error_message": str(error)},
            status=403,
        )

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
        except PermissionDeniedError as error:
            return render(
                request,
                "403.html",
                {"error_message": str(error)},
                status=403,
            )
        except BusinessRuleError as error:
            form.add_error(None, str(error))
        else:
            messages.success(request, "رویداد شما ویرایش شد.")
            return redirect("event_detail", event_id=updated_event.pk)
    return render(
        request,
        "events/event_form.html",
        {"event": event, "form": form},
    )


@role_required(User.Role.ORGANIZER)
@require_POST
def cancel_event_view(request, event_id):
    try:
        cancel_event_service(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except PermissionDeniedError as error:
        return render(
            request,
            "403.html",
            {"error_message": str(error)},
            status=403,
        )
    except BusinessRuleError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "رویداد لغو شد.")
    return redirect("my_events")


@role_required(User.Role.ORGANIZER)
def attendees_view(request, event_id):
    try:
        event, confirmed, waitlisted, confirmed_count, waitlist_count = get_attendees(
            request.user,
            event_id,
        )
    except EventNotFoundError:
        raise Http404
    except PermissionDeniedError as error:
        return render(
            request,
            "403.html",
            {"error_message": str(error)},
            status=403,
        )
    return render(
        request,
        "events/attendees.html",
        {
            "event": event,
            "confirmed_attendees": confirmed,
            "waitlisted_attendees": waitlisted,
            "confirmed_count": confirmed_count,
            "waitlist_count": waitlist_count,
            "event_id": event_id,
        },
    )
