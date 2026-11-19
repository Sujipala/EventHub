"""
Search / filter / sort logic shared by the HTML list view, the calendar and the REST API.
Keeping it in one function means the behaviour is identical (and testable) everywhere.
"""
import datetime as dt

from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_date

SORT_CHOICES = [
    ("soonest", "Soonest first"),
    ("latest", "Recently added"),
    ("popular", "Most popular"),
]
WHEN_CHOICES = [
    ("", "Any time"),
    ("today", "Today"),
    ("tomorrow", "Tomorrow"),
    ("week", "Next 7 days"),
    ("weekend", "This weekend"),
    ("month", "This month"),
]


def _when_range(when: str, today: dt.date):
    if when == "today":
        return today, today
    if when == "tomorrow":
        d = today + dt.timedelta(days=1)
        return d, d
    if when == "week":
        return today, today + dt.timedelta(days=7)
    if when == "weekend":
        saturday = today + dt.timedelta(days=(5 - today.weekday()) % 7)
        if today.weekday() == 6:  # Sunday: the weekend is today
            return today, today
        return saturday, saturday + dt.timedelta(days=1)
    if when == "month":
        nxt = (today.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
        return today, nxt - dt.timedelta(days=1)
    return None


def filter_events(qs, params):
    """`params` is any mapping (request.GET / DRF query_params)."""
    today = timezone.localdate()
    get = lambda k: (params.get(k) or "").strip()  # noqa: E731

    if q := get("q"):
        qs = qs.filter(title__icontains=q)
    if loc := get("location"):
        qs = qs.filter(Q(city__icontains=loc) | Q(venue__icontains=loc) | Q(state__icontains=loc))
    if category := get("category"):
        qs = qs.filter(category__slug=category)
    if city := get("city"):
        qs = qs.filter(city__iexact=city)
    if get("festival") in {"1", "true", "on"}:
        qs = qs.filter(is_festival=True)
    if get("free") in {"1", "true", "on"}:
        qs = qs.filter(is_free=True)

    day = parse_date(get("date")) if get("date") else None
    if day:
        qs = qs.filter(start_date__lte=day, end_date__gte=day)
    elif rng := _when_range(get("when"), today):
        qs = qs.filter(start_date__lte=rng[1], end_date__gte=rng[0])
    elif get("past") not in {"1", "true", "on"}:
        qs = qs.upcoming()  # "Filter by upcoming events" is the default behaviour

    sort = get("sort") or "soonest"
    if sort == "latest":
        qs = qs.order_by("-created_at")
    elif sort == "popular":
        qs = qs.with_counts().order_by("-reg_count", "-fav_count", "start_date")
    else:
        qs = qs.order_by("start_date", "start_time")
    return qs
