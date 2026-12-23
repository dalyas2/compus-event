from uuid import UUID

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from accounts.models import User
from events import exports, jalali
from events.forms import AnnouncementForm, EventForm, FeedbackForm
from events.permissions import role_required
from events.services.attendance_service import (
    check_in_is_open,
    get_ticket_for_organizer,
    save_feedback,
    set_attendance,
)
from events.services.exceptions import (
    BusinessRuleError,
    EventNotFoundError,
    PermissionDeniedError,
)
from events.services.notification_service import list_notifications, mark_all_read
from events.services.queries import (
    CATEGORY_STYLES,
    PERIOD_CHOICES,
    SORT_CHOICES,
    get_event_categories,
    get_event_detail_data,
    get_attendees,
    get_organizer_event,
    get_organizer_events,
    get_home_data,
    get_month_calendar,
    get_organizer_summary,
    get_student_agenda,
    get_ticket,
    list_events,
    list_saved_events,
    list_similar_events,
    with_user_state,
)
from events.services.event_service import (
    announce_to_registrants,
    cancel_event as cancel_event_service,
    create_event,
    update_event,
)
from events.services.registration_service import (
    cancel_registration as cancel_registration_service,
    register_for_event as register_for_event_service,
)
from events.services.saved_event_service import toggle_saved_event


def _forbidden(request, error):
    return render(request, "403.html", {"error_message": str(error)}, status=403)


def _safe_next_url(request):
    """Return the posted return address only when it stays on this site."""
    next_url = request.POST.get("next", "")
    if url_has_allowed_host_and_scheme(
        next_url,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return next_url
    return ""


def _month_context(request, default):
    """Prepare the Jalali month chosen with ?month=1405-10, or the default day's month."""
    today = jalali.to_jalali(timezone.now())
    year, month = default.year, default.month
    requested = jalali.latin_digits(request.GET.get("month", ""))
    if requested:
        try:
            year, month = (int(part) for part in requested.split("-"))
        except ValueError:
            raise Http404
        if not (jalali.MIN_YEAR <= year <= jalali.MAX_YEAR and 1 <= month <= 12):
            raise Http404
    weeks = get_month_calendar(year, month)
    return {
        "weeks": weeks,
        "month_events": [
            day for week in weeks for day in week if day and day["events"]
        ],
        "month_title": f"{jalali.MONTH_NAMES[month - 1]} {jalali.fa_digits(year)}",
        "weekday_names": jalali.WEEKDAY_NAMES,
        "previous": "{}-{}".format(*jalali.previous_month(year, month)),
        "next": "{}-{}".format(*jalali.next_month(year, month)),
        "is_current": (year, month) == (today.year, today.month),
    }


def home(request):
    context = get_home_data(request.user)
    agenda = context["agenda_events"]
    # Open the calendar where something is happening.
    default = agenda[0].start_time if agenda else timezone.now()
    context.update(_month_context(request, jalali.to_jalali(default)))
    return render(request, "home.html", context)


def event_list(request):
    search = request.GET.get("search", "").strip()
    category = request.GET.get("category", "").strip()
    period = request.GET.get("period", "").strip()
    sort = request.GET.get("sort", "").strip()
    available = request.GET.get("available") == "1"
    events = list_events(
        search=search or None,
        category=category or None,
        period=period or None,
        available=available,
        sort=sort or None,
    )
    page_obj = Paginator(events, 6).get_page(request.GET.get("page"))
    page_obj.object_list = with_user_state(page_obj.object_list, request.user)
    query_params = request.GET.copy()
    query_params.pop("page", None)
    context = {
        "events": page_obj,
        "page_obj": page_obj,
        "categories": get_event_categories(),
        "search": search,
        "selected_category": category,
        "periods": PERIOD_CHOICES,
        "selected_period": period,
        "sorts": SORT_CHOICES,
        "selected_sort": sort,
        "available_only": available,
        "has_filters": any((search, category, period, available)),
        "query_params": query_params.urlencode(),
    }
    return render(request, "events/event_list.html", context)


def event_detail(request, event_id):
    try:
        context = get_event_detail_data(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    event = context["event"]
    context["google_calendar_url"] = exports.google_calendar_url(event)
    context["similar_events"] = with_user_state(
        list_similar_events(event),
        request.user,
    )
    context["login_url"] = f"{reverse('login')}?next={request.path}"
    return render(request, "events/event_detail.html", context)


def event_calendar(request):
    """Show one Jalali month, chosen with ?month=1405-10."""
    today = jalali.to_jalali(timezone.now())
    return render(request, "events/calendar.html", _month_context(request, today))


def event_ics_view(request, event_id):
    try:
        event = get_event_detail_data(request.user, event_id)["event"]
    except EventNotFoundError:
        raise Http404
    url = request.build_absolute_uri(reverse("event_detail", args=[event.pk]))
    response = HttpResponse(
        exports.build_ics(event, url, request.get_host()),
        content_type="text/calendar; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="event-{event.pk}.ics"'
    return response


@role_required(User.Role.STUDENT, User.Role.ORGANIZER)
def my_events(request):
    if request.user.role == User.Role.STUDENT:
        upcoming, archive = get_student_agenda(request.user)
        return render(
            request,
            "events/my_events.html",
            {"upcoming": upcoming, "archive": archive},
        )
    return render(
        request,
        "events/organizer_events.html",
        {
            "events": get_organizer_events(request.user),
            "summary": get_organizer_summary(request.user),
        },
    )


@role_required(User.Role.STUDENT)
@require_POST
def register_for_event_view(request, event_id):
    try:
        registration = register_for_event_service(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except BusinessRuleError as error:
        messages.error(request, str(error))
    else:
        if registration.status == registration.Status.CONFIRMED:
            messages.success(request, "ثبت‌نام شما برای این رویداد انجام شد.")
        else:
            messages.info(
                request,
                "ظرفیت تکمیل است و شما به لیست انتظار اضافه شدید. "
                "اگر جایی باز شود، خودکار ثبت‌نام و باخبر می‌شوید.",
            )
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


def _copied_event_data(request):
    """Prefill a new event from one of the organizer's own events (?copy=<id>)."""
    source_id = request.GET.get("copy", "")
    if not (source_id.isascii() and source_id.isdigit()):
        return None
    try:
        source = get_organizer_event(request.user, int(source_id))
    except (BusinessRuleError, OverflowError):
        return None
    fields = ("title", "description", "category", "location", "capacity", "online_url")
    return {field: getattr(source, field) for field in fields}


@role_required(User.Role.ORGANIZER)
def create_event_view(request):
    form = EventForm(request.POST or None, initial=_copied_event_data(request))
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
            "attended_count": sum(1 for item in confirmed if item.checked_in_at),
            "check_in_open": check_in_is_open(event),
            "announcement_form": AnnouncementForm(),
        },
    )


@role_required(User.Role.ORGANIZER)
def attendees_csv_view(request, event_id):
    try:
        _event, confirmed, waitlisted, _count, _waiting = get_attendees(
            request.user,
            event_id,
        )
    except EventNotFoundError:
        raise Http404
    except PermissionDeniedError as error:
        return _forbidden(request, error)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = (
        f'attachment; filename="attendees-{event_id}.csv"'
    )
    exports.write_attendees_csv(response, confirmed + waitlisted)
    return response


@role_required(User.Role.ORGANIZER)
@require_POST
def announce_view(request, event_id):
    form = AnnouncementForm(request.POST)
    message = form.cleaned_data["message"] if form.is_valid() else ""
    try:
        count = announce_to_registrants(request.user, event_id, message)
    except EventNotFoundError:
        raise Http404
    except PermissionDeniedError as error:
        return _forbidden(request, error)
    except BusinessRuleError as error:
        reason = form.errors.get("message", [str(error)])[0] if request.POST.get(
            "message"
        ) else str(error)
        messages.error(request, reason)
    else:
        messages.success(
            request,
            f"پیام شما برای {jalali.fa_digits(count)} نفر ارسال شد.",
        )
    return redirect("event_attendees", event_id=event_id)


@role_required(User.Role.ORGANIZER)
def check_in_view(request, event_id):
    """Accept a typed or pasted ticket code and open the matching ticket."""
    try:
        event = get_organizer_event(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    except PermissionDeniedError as error:
        return _forbidden(request, error)

    if request.method == "POST":
        raw_code = request.POST.get("code", "").strip().rstrip("/").split("/")[-1]
        try:
            registration = get_ticket_for_organizer(request.user, UUID(raw_code))
            if registration.event_id != event.pk:
                raise BusinessRuleError("این بلیت برای رویداد دیگری است.")
            set_attendance(request.user, registration.ticket_code)
        except ValueError:
            messages.error(request, "کد بلیت درست وارد نشده است.")
        except BusinessRuleError as error:
            messages.error(request, str(error))
        else:
            name = registration.user.get_full_name() or registration.user.username
            messages.success(request, f"حضور {name} ثبت شد.")
        return redirect("event_check_in", event_id=event.pk)

    _event, confirmed, _waitlisted, count, _waiting = get_attendees(
        request.user,
        event_id,
    )
    return render(
        request,
        "events/check_in.html",
        {
            "event": event,
            "check_in_open": check_in_is_open(event),
            "confirmed_count": count,
            "attended_count": sum(1 for item in confirmed if item.checked_in_at),
        },
    )


@role_required(User.Role.ORGANIZER)
def check_in_ticket_view(request, ticket_code):
    """Show a scanned ticket on GET; record or undo attendance on POST."""
    try:
        registration = get_ticket_for_organizer(request.user, ticket_code)
    except PermissionDeniedError as error:
        return _forbidden(request, error)
    except BusinessRuleError:
        raise Http404

    if request.method == "POST":
        present = request.POST.get("undo") != "1"
        try:
            set_attendance(request.user, ticket_code, present=present)
        except BusinessRuleError as error:
            messages.error(request, str(error))
        else:
            messages.success(
                request,
                "حضور ثبت شد." if present else "ثبت حضور برداشته شد.",
            )
        next_url = _safe_next_url(request)
        if next_url:
            return redirect(next_url)
        return redirect("check_in_ticket", ticket_code=ticket_code)
    return render(
        request,
        "events/check_in_ticket.html",
        {
            "registration": registration,
            "event": registration.event,
            "can_check_in": check_in_is_open(registration.event)
            and registration.status == registration.Status.CONFIRMED,
        },
    )


@role_required(User.Role.STUDENT)
def ticket_view(request, event_id):
    try:
        registration = get_ticket(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    url = request.build_absolute_uri(
        reverse("check_in_ticket", args=[registration.ticket_code])
    )
    return render(
        request,
        "events/ticket.html",
        {
            "registration": registration,
            "event": registration.event,
            "category_css_class": CATEGORY_STYLES[registration.event.category][0],
            "qr_code": mark_safe(exports.qr_svg(url)),
        },
    )


@role_required(User.Role.STUDENT)
def saved_events(request):
    return render(
        request,
        "events/saved_events.html",
        {"events": with_user_state(list_saved_events(request.user), request.user)},
    )


@role_required(User.Role.STUDENT)
@require_POST
def toggle_saved_view(request, event_id):
    try:
        is_saved = toggle_saved_event(request.user, event_id)
    except EventNotFoundError:
        raise Http404
    messages.success(
        request,
        "رویداد ذخیره شد." if is_saved else "رویداد از ذخیره‌ها برداشته شد.",
    )
    next_url = _safe_next_url(request)
    if next_url:
        return redirect(next_url)
    return redirect("event_detail", event_id=event_id)


@role_required(User.Role.STUDENT)
@require_POST
def feedback_view(request, event_id):
    form = FeedbackForm(request.POST)
    if not form.is_valid():
        messages.error(request, "یک امتیاز از ۱ تا ۵ انتخاب کنید. نظر حداکثر ۱۰۰۰ نویسه است.")
        return redirect("event_detail", event_id=event_id)
    try:
        save_feedback(
            request.user,
            event_id,
            form.cleaned_data["rating"],
            form.cleaned_data["comment"],
        )
    except BusinessRuleError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "بازخورد شما ثبت شد.")
    return redirect("event_detail", event_id=event_id)


@login_required
def notifications_view(request):
    """List notifications on GET; mark all of them read on POST."""
    if request.method == "POST":
        mark_all_read(request.user)
        return redirect("notifications")
    page_obj = Paginator(list_notifications(request.user), 15).get_page(
        request.GET.get("page")
    )
    return render(request, "events/notifications.html", {"page_obj": page_obj})
