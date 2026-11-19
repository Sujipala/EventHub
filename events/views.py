import calendar
import datetime as dt
from collections import defaultdict

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import organizer_required
from notifications.services import notify, notify_many

from .filters import SORT_CHOICES, WHEN_CHOICES, filter_events
from .forms import EventForm
from .models import Category, Event, Favorite

CARD_SECTION_SIZE = 6
SCHEDULE_FIELDS = {"start_date", "end_date", "start_time", "end_time", "venue", "city", "state"}


def _cards(qs):
    qs = qs.select_related("category", "organizer")
    if "reg_count" not in qs.query.annotations:
        qs = qs.with_counts()
    return qs


def _favorite_ids(user):
    if user.is_authenticated:
        return set(Favorite.objects.filter(user=user).values_list("event_id", flat=True))
    return set()


def _active_city(request):
    """City used for the 'near you' section: ?city= > profile city > last chosen."""
    chosen = (request.GET.get("city") or "").strip()
    if chosen:
        request.session["city"] = chosen[:100]
    if request.GET.get("city") == "" and "city" in request.GET:
        request.session.pop("city", None)
    if request.user.is_authenticated and request.user.city and "city" not in request.session:
        return request.user.city
    return request.session.get("city", "")


def recommended_events(user, limit=6):
    """Content-based recommendations: categories the user registered for / saved, plus their city."""
    from registrations.models import Registration

    base = Event.objects.published().upcoming()
    reg_events = Registration.objects.filter(user=user, status="confirmed").values_list("event_id", flat=True)
    fav_events = Favorite.objects.filter(user=user).values_list("event_id", flat=True)
    category_ids = set(Event.objects.filter(Q(id__in=reg_events) | Q(id__in=fav_events)).values_list("category_id", flat=True))
    qs = base.exclude(id__in=reg_events).exclude(organizer=user)
    if category_ids:
        score = Q(category_id__in=category_ids)
        if user.city:
            qs = qs.filter(score | Q(city__iexact=user.city))
        else:
            qs = qs.filter(score)
    elif user.city:
        qs = qs.filter(city__iexact=user.city)
    else:
        return Event.objects.none()
    return qs.order_by("start_date")[:limit]


def home(request):
    base = Event.objects.published().upcoming()
    city = _active_city(request)
    ctx = {
        "featured": _cards(base.filter(is_featured=True).order_by("start_date"))[:CARD_SECTION_SIZE],
        "upcoming": _cards(base.order_by("start_date", "start_time"))[:8],
        "popular": _cards(base.popular())[:CARD_SECTION_SIZE],
        "trending": _cards(base.trending())[:CARD_SECTION_SIZE],
        "festivals": _cards(base.filter(is_festival=True).order_by("start_date"))[:CARD_SECTION_SIZE],
        "recent": _cards(Event.objects.published().upcoming().order_by("-created_at"))[:CARD_SECTION_SIZE],
        "categories": Category.objects.filter(is_active=True).annotate(
            event_count=Count("events", filter=Q(events__status="approved", events__end_date__gte=timezone.localdate()))
        ),
        "city": city,
        "nearby": _cards(base.filter(city__iexact=city).order_by("start_date"))[:CARD_SECTION_SIZE] if city else [],
        "city_options": list(base.order_by("city").values_list("city", flat=True).distinct()),
        "fav_ids": _favorite_ids(request.user),
        "stats": {
            "events": base.count(),
            "cities": base.values("city").distinct().count(),
            "categories": Category.objects.filter(is_active=True).count(),
        },
    }
    if request.user.is_authenticated:
        ctx["recommended"] = _cards(recommended_events(request.user)) if recommended_events(request.user).exists() else []
    return render(request, "events/home.html", ctx)


def event_list(request):
    qs = filter_events(Event.objects.published().select_related("category", "organizer"), request.GET)
    qs = _cards(qs)
    page = Paginator(qs, 9).get_page(request.GET.get("page"))
    params = request.GET.copy()
    params.pop("page", None)
    ctx = {
        "page_obj": page,
        "categories": Category.objects.filter(is_active=True),
        "cities": Event.objects.published().order_by("city").values_list("city", flat=True).distinct(),
        "sort_choices": SORT_CHOICES,
        "when_choices": WHEN_CHOICES,
        "querystring": params.urlencode(),
        "filters_active": any(v for k, v in params.items() if k not in {"sort"}),
        "fav_ids": _favorite_ids(request.user),
        "values": request.GET,
    }
    return render(request, "events/list.html", ctx)


def event_detail(request, slug):
    event = get_object_or_404(Event.objects.select_related("category", "organizer").with_counts(), slug=slug)
    if not event.is_published and not event.can_be_managed_by(request.user):
        raise Http404
    if event.is_published and not event.can_be_managed_by(request.user):
        Event.objects.filter(pk=event.pk).update(views_count=F("views_count") + 1)

    registration = None
    if request.user.is_authenticated:
        registration = event.registrations.filter(user=request.user).first()
    related = _cards(Event.objects.published().upcoming().filter(category=event.category).exclude(pk=event.pk).order_by("start_date"))[:3]
    ctx = {
        "event": event,
        "registration": registration,
        "is_favorite": request.user.is_authenticated and event.favorites.filter(user=request.user).exists(),
        "can_manage": event.can_be_managed_by(request.user),
        "related": related,
        "fav_ids": _favorite_ids(request.user),
        "share_url": request.build_absolute_uri(event.get_absolute_url()),
    }
    return render(request, "events/detail.html", ctx)


# ---------------------------------------------------------------- management
@organizer_required
def event_create(request):
    form = EventForm(request.POST or None, request.FILES or None, initial={"contact_email": request.user.email, "contact_phone": request.user.phone, "city": request.user.city, "state": request.user.state})
    if request.method == "POST" and form.is_valid():
        event = form.save(commit=False)
        event.organizer = request.user
        # Admin-created events are trusted; everything else goes through approval.
        event.status = Event.Status.APPROVED if request.user.is_admin_role else Event.Status.PENDING
        event.save()
        if event.status == Event.Status.PENDING:
            admins = User.objects.filter(Q(role=User.Role.ADMIN) | Q(is_superuser=True), is_active=True).distinct()
            notify_many(admins, f'New event "{event.title}" is waiting for approval.', kind="warning", link="/manage/events/?status=pending")
            messages.success(request, "Event submitted! It will appear publicly once an administrator approves it.")
        else:
            messages.success(request, "Event published.")
        return redirect(event.get_absolute_url())
    return render(request, "events/form.html", {"form": form, "mode": "create"})


@organizer_required
def event_edit(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if not event.can_be_managed_by(request.user):
        raise Http404
    if event.status == Event.Status.CANCELLED:
        messages.warning(request, "Cancelled events cannot be edited.")
        return redirect(event.get_absolute_url())
    form = EventForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == "POST" and form.is_valid():
        schedule_changed = bool(SCHEDULE_FIELDS & set(form.changed_data))
        event = form.save(commit=False)
        resubmitted = False
        if event.status == Event.Status.REJECTED and not request.user.is_admin_role:
            event.status, event.rejection_reason, resubmitted = Event.Status.PENDING, "", True
        event.save()
        if schedule_changed and event.is_published:
            from registrations.models import Registration

            attendees = User.objects.filter(registrations__event=event, registrations__status=Registration.Status.CONFIRMED)
            notify_many(attendees, f'Important update: details of "{event.title}" have changed. Please review the schedule and venue.', kind="warning", link=event.get_absolute_url())
        messages.success(request, "Event updated." + (" It was re-submitted for approval." if resubmitted else ""))
        return redirect(event.get_absolute_url())
    return render(request, "events/form.html", {"form": form, "mode": "edit", "event": event})


@organizer_required
def event_delete(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if not event.can_be_managed_by(request.user):
        raise Http404
    if request.method == "POST":
        from registrations.models import Registration

        attendees = list(User.objects.filter(registrations__event=event, registrations__status=Registration.Status.CONFIRMED))
        title = event.title
        event.delete()
        notify_many(attendees, f'"{title}" has been removed by the organizer.', kind="danger")
        messages.success(request, f'"{title}" was deleted.')
        return redirect("dashboard:organizer" if not request.user.is_admin_role else "dashboard:admin_events")
    return render(request, "events/confirm_delete.html", {"event": event})


@organizer_required
@require_POST
def event_cancel(request, slug):
    event = get_object_or_404(Event, slug=slug)
    if not event.can_be_managed_by(request.user):
        raise Http404
    if event.status == Event.Status.CANCELLED:
        return redirect(event.get_absolute_url())
    event.status = Event.Status.CANCELLED
    event.save(update_fields=["status", "updated_at"])
    attendees = User.objects.filter(registrations__event=event, registrations__status="confirmed")
    notify_many(attendees, f'"{event.title}" has been cancelled by the organizer.', kind="danger", link=event.get_absolute_url())
    messages.info(request, "Event cancelled and registered attendees were notified.")
    return redirect(event.get_absolute_url())


# ---------------------------------------------------------------- favourites
@login_required
@require_POST
def toggle_favorite(request, slug):
    event = get_object_or_404(Event, slug=slug)
    fav = Favorite.objects.filter(user=request.user, event=event).first()
    if fav:
        fav.delete()
        saved = False
    else:
        if not event.is_published:
            raise Http404
        Favorite.objects.get_or_create(user=request.user, event=event)
        saved = True
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"saved": saved, "count": event.favorites.count()})
    messages.success(request, "Added to your favorites." if saved else "Removed from favorites.")
    return redirect(request.POST.get("next") if (request.POST.get("next", "").startswith("/") and not request.POST.get("next", "").startswith("//")) else event.get_absolute_url())


@login_required
def favorite_list(request):
    qs = _cards(Event.objects.filter(favorites__user=request.user).order_by("-favorites__created_at"))
    page = Paginator(qs, 9).get_page(request.GET.get("page"))
    return render(request, "events/favorites.html", {"page_obj": page, "fav_ids": _favorite_ids(request.user)})


# ---------------------------------------------------------------- calendar
def calendar_view(request):
    today = timezone.localdate()
    try:
        year, month = int(request.GET.get("year", today.year)), int(request.GET.get("month", today.month))
        first = dt.date(year, month, 1)
    except (ValueError, OverflowError):
        first = today.replace(day=1)
    last = first.replace(day=calendar.monthrange(first.year, first.month)[1])

    events = Event.objects.published().filter(start_date__lte=last, end_date__gte=first).select_related("category").order_by("start_time")
    by_day = defaultdict(list)
    for ev in events:
        d = max(ev.start_date, first)
        while d <= min(ev.end_date, last):
            by_day[d].append(ev)
            d += dt.timedelta(days=1)

    weeks = []
    for week in calendar.Calendar(firstweekday=0).monthdatescalendar(first.year, first.month):
        weeks.append([{"date": d, "in_month": d.month == first.month, "is_today": d == today, "events": by_day.get(d, [])} for d in week])

    prev_m = (first - dt.timedelta(days=1)).replace(day=1)
    next_m = last + dt.timedelta(days=1)
    return render(request, "events/calendar.html", {
        "weeks": weeks, "first": first, "prev": prev_m, "next": next_m, "today": today,
        "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "event_total": events.count(),
    })
