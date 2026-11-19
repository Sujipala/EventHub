import csv
import datetime as dt

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import admin_required, organizer_required
from events.forms import CategoryForm, RejectForm
from events.models import Category, Event
from notifications.services import notify
from registrations.models import Registration

S = Event.Status
R = Registration.Status


def _daily_series(qs, field="created_at", days=14):
    """Counts per day for the last `days` days (zero-filled) -> (labels, values)."""
    today = timezone.localdate()
    start = today - dt.timedelta(days=days - 1)
    rows = qs.filter(**{f"{field}__date__gte": start}).annotate(d=TruncDate(field)).values("d").annotate(n=Count("id"))
    lookup = {r["d"]: r["n"] for r in rows}
    labels = [(start + dt.timedelta(days=i)) for i in range(days)]
    return [d.strftime("%d %b") for d in labels], [lookup.get(d, 0) for d in labels]


def _qs(request):
    """Current query string without `page`, so pagination links keep the active filters."""
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


def home(request):
    """/manage/ sends each role to its own dashboard."""
    if not request.user.is_authenticated:
        return redirect("accounts:login")
    return redirect("dashboard:admin_overview" if request.user.is_admin_role else "dashboard:organizer")


# =========================================================== organizer
@organizer_required
def organizer_dashboard(request):
    events = Event.objects.filter(organizer=request.user).select_related("category").with_counts()
    regs = Registration.objects.filter(event__organizer=request.user, status=R.CONFIRMED)
    counts = {s: events.filter(status=s).count() for s in (S.PENDING, S.APPROVED, S.REJECTED, S.CANCELLED)}
    labels, values = _daily_series(regs)
    top = list(events.order_by("-reg_count")[:6])
    ctx = {
        "events": events.order_by("-created_at"),
        "stats": {
            "total": events.count(), "pending": counts[S.PENDING], "approved": counts[S.APPROVED],
            "rejected": counts[S.REJECTED], "cancelled": counts[S.CANCELLED],
            "registrations": regs.count(), "attended": regs.filter(attended=True).count(),
        },
        "chart": {
            "daily": {"labels": labels, "values": values},
            "per_event": {"labels": [e.title[:22] for e in top], "registered": [e.reg_count for e in top], "capacity": [e.capacity for e in top]},
        },
        "recent_regs": regs.select_related("user", "event").order_by("-created_at")[:8],
    }
    return render(request, "dashboard/organizer.html", ctx)


def _managed_event_or_404(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if not event.can_be_managed_by(request.user):
        raise Http404
    return event


@organizer_required
def attendees(request, slug):
    event = _managed_event_or_404(request, slug)
    qs = event.registrations.select_related("user")
    q, status = request.GET.get("q", "").strip(), request.GET.get("status", "")
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__email__icontains=q) | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
    if status in {R.CONFIRMED, R.CANCELLED}:
        qs = qs.filter(status=status)
    confirmed = event.registrations.filter(status=R.CONFIRMED)
    ctx = {
        "event": event, "page_obj": Paginator(qs.order_by("-created_at"), 20).get_page(request.GET.get("page")),
        "q": q, "status": status, "querystring": _qs(request),
        "summary": {"confirmed": confirmed.count(), "attended": confirmed.filter(attended=True).count(), "cancelled": event.registrations.filter(status=R.CANCELLED).count()},
    }
    return render(request, "dashboard/attendees.html", ctx)


@organizer_required
def export_attendees(request, slug):
    event = _managed_event_or_404(request, slug)
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="{event.slug}-attendees.csv"'
    writer = csv.writer(response)
    writer.writerow(["Name", "Username", "Email", "Phone", "Status", "Registered at", "Attended"])
    for r in event.registrations.select_related("user").order_by("created_at"):
        # Prefix cells that could be interpreted as spreadsheet formulas (CSV injection).
        safe = lambda v: f"'{v}" if str(v)[:1] in "=+-@" else v  # noqa: E731
        writer.writerow([safe(r.user.display_name), safe(r.user.username), r.user.email, r.user.phone, r.status, r.created_at.strftime("%Y-%m-%d %H:%M"), "Yes" if r.attended else "No"])
    return response


@organizer_required
@require_POST
def toggle_attendance(request, pk):
    reg = get_object_or_404(Registration.objects.select_related("event", "user"), pk=pk)
    if not reg.event.can_be_managed_by(request.user):
        raise Http404
    if not reg.is_confirmed:
        messages.error(request, "Cancelled registrations cannot be checked in.")
    else:
        reg.attended = not reg.attended
        reg.attended_at = timezone.now() if reg.attended else None
        reg.save(update_fields=["attended", "attended_at"])
        messages.success(request, f"{reg.user.display_name} marked {'present' if reg.attended else 'absent'}.")
    return redirect("dashboard:attendees", slug=reg.event.slug)


@organizer_required
@require_POST
def remove_registration(request, pk):
    reg = get_object_or_404(Registration.objects.select_related("event", "user"), pk=pk)
    if not reg.event.can_be_managed_by(request.user):
        raise Http404
    if reg.is_confirmed:
        reg.status, reg.cancelled_at = R.CANCELLED, timezone.now()
        reg.save(update_fields=["status", "cancelled_at"])
        notify(reg.user, f'Your registration for "{reg.event.title}" was cancelled by the organizer.', kind="warning", link=reg.event.get_absolute_url())
        messages.info(request, "Registration cancelled and the attendee was notified.")
    return redirect("dashboard:attendees", slug=reg.event.slug)


# =========================================================== administrator
@admin_required
def admin_overview(request):
    events = Event.objects.all()
    regs = Registration.objects.filter(status=R.CONFIRMED)
    labels, reg_values = _daily_series(regs)
    _, user_values = _daily_series(User.objects.all(), field="date_joined")
    by_category = list(Category.objects.annotate(n=Count("events", filter=Q(events__status=S.APPROVED))).filter(n__gt=0).values_list("name", "n"))
    ctx = {
        "stats": {
            "users": User.objects.count(), "organizers": User.objects.filter(role=User.Role.ORGANIZER).count(),
            "events": events.count(), "pending": events.filter(status=S.PENDING).count(),
            "approved": events.filter(status=S.APPROVED).count(), "rejected": events.filter(status=S.REJECTED).count(),
            "registrations": regs.count(), "categories": Category.objects.count(),
        },
        "pending_events": events.filter(status=S.PENDING).select_related("organizer", "category").order_by("created_at")[:6],
        "latest_users": User.objects.order_by("-date_joined")[:6],
        "chart": {
            "daily": {"labels": labels, "registrations": reg_values, "users": user_values},
            "categories": {"labels": [c[0] for c in by_category], "values": [c[1] for c in by_category]},
            "status": {"labels": ["Pending", "Approved", "Rejected", "Cancelled"], "values": [events.filter(status=s).count() for s in (S.PENDING, S.APPROVED, S.REJECTED, S.CANCELLED)]},
        },
    }
    return render(request, "dashboard/admin_overview.html", ctx)


@admin_required
def admin_events(request):
    qs = Event.objects.select_related("organizer", "category").with_counts().order_by("-created_at")
    status, q = request.GET.get("status", ""), request.GET.get("q", "").strip()
    if status in {s.value for s in S}:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(city__icontains=q) | Q(organizer__username__icontains=q))
    ctx = {
        "page_obj": Paginator(qs, 15).get_page(request.GET.get("page")), "status": status, "q": q, "querystring": _qs(request),
        "statuses": S.choices, "reject_form": RejectForm(),
    }
    return render(request, "dashboard/admin_events.html", ctx)


def _back(request, default="dashboard:admin_events"):
    nxt = request.POST.get("next", "")
    return redirect(nxt if nxt.startswith("/manage/") else default)


@admin_required
@require_POST
def event_approve(request, slug):
    event = get_object_or_404(Event, slug=slug)
    event.status, event.rejection_reason = S.APPROVED, ""
    event.save(update_fields=["status", "rejection_reason", "updated_at"])
    notify(event.organizer, f'Great news! "{event.title}" has been approved and is now public.', kind="success", link=event.get_absolute_url())
    messages.success(request, f'"{event.title}" approved.')
    return _back(request)


@admin_required
@require_POST
def event_reject(request, slug):
    event = get_object_or_404(Event, slug=slug)
    form = RejectForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Please give a short reason for the rejection.")
        return _back(request)
    event.status, event.rejection_reason = S.REJECTED, form.cleaned_data["reason"]
    event.save(update_fields=["status", "rejection_reason", "updated_at"])
    notify(event.organizer, f'"{event.title}" was rejected: {event.rejection_reason}', kind="danger", link=event.get_absolute_url())
    messages.info(request, f'"{event.title}" rejected.')
    return _back(request)


@admin_required
@require_POST
def event_feature(request, slug):
    event = get_object_or_404(Event, slug=slug)
    event.is_featured = not event.is_featured
    event.save(update_fields=["is_featured", "updated_at"])
    messages.success(request, f'"{event.title}" {"is now featured" if event.is_featured else "removed from featured"}.')
    return _back(request)


@admin_required
def admin_users(request):
    qs = User.objects.annotate(event_count=Count("organized_events", distinct=True), reg_count=Count("registrations", filter=Q(registrations__status=R.CONFIRMED), distinct=True)).order_by("-date_joined")
    role, q = request.GET.get("role", ""), request.GET.get("q", "").strip()
    if role in {r.value for r in User.Role}:
        qs = qs.filter(role=role)
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(email__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q))
    ctx = {"page_obj": Paginator(qs, 15).get_page(request.GET.get("page")), "role": role, "q": q, "roles": User.Role.choices, "querystring": _qs(request)}
    return render(request, "dashboard/admin_users.html", ctx)


def _editable_user(request, pk):
    target = get_object_or_404(User, pk=pk)
    if target.pk == request.user.pk:
        messages.error(request, "You cannot change your own role or status here.")
        return None
    if target.is_superuser and not request.user.is_superuser:
        messages.error(request, "Only a superuser can modify another superuser.")
        return None
    return target


@admin_required
@require_POST
def user_role(request, pk):
    target = _editable_user(request, pk)
    if target:
        new_role = request.POST.get("role")
        if new_role in {r.value for r in User.Role}:
            target.role = new_role
            target.save(update_fields=["role"])
            notify(target, f"Your account role is now: {target.get_role_display()}.", kind="info")
            messages.success(request, f"{target.username} is now {target.get_role_display()}.")
    return redirect(request.POST.get("next") if request.POST.get("next", "").startswith("/manage/") else "dashboard:admin_users")


@admin_required
@require_POST
def user_toggle(request, pk):
    target = _editable_user(request, pk)
    if target:
        target.is_active = not target.is_active
        target.save(update_fields=["is_active"])
        messages.success(request, f"{target.username} {'activated' if target.is_active else 'deactivated'}.")
    return redirect(request.POST.get("next") if request.POST.get("next", "").startswith("/manage/") else "dashboard:admin_users")


@admin_required
def admin_categories(request):
    cats = Category.objects.annotate(event_count=Count("events"))
    return render(request, "dashboard/admin_categories.html", {"categories": cats})


@admin_required
def category_form(request, pk=None):
    instance = get_object_or_404(Category, pk=pk) if pk else None
    form = CategoryForm(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Category saved.")
        return redirect("dashboard:admin_categories")
    return render(request, "dashboard/category_form.html", {"form": form, "category": instance})


@admin_required
@require_POST
def category_delete(request, pk):
    cat = get_object_or_404(Category, pk=pk)
    if cat.events.exists():
        messages.error(request, "This category has events. Deactivate it instead of deleting.")
    else:
        cat.delete()
        messages.success(request, "Category deleted.")
    return redirect("dashboard:admin_categories")


@admin_required
def admin_registrations(request):
    qs = Registration.objects.select_related("user", "event").order_by("-created_at")
    status, q = request.GET.get("status", ""), request.GET.get("q", "").strip()
    if status in {R.CONFIRMED, R.CANCELLED}:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(event__title__icontains=q))
    ctx = {"page_obj": Paginator(qs, 20).get_page(request.GET.get("page")), "status": status, "q": q, "querystring": _qs(request),
           "totals": {"confirmed": Registration.objects.filter(status=R.CONFIRMED).count(), "cancelled": Registration.objects.filter(status=R.CANCELLED).count(), "attended": Registration.objects.filter(attended=True).count()}}
    return render(request, "dashboard/admin_registrations.html", ctx)
