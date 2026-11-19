"""Small factory helpers shared by the test-suites."""
import datetime as dt
import io

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from accounts.models import User
from events.models import Category, Event

PASSWORD = "Str0ng!Pass#2026"


def make_user(username="alice", role=User.Role.USER, **extra):
    extra.setdefault("email", f"{username}@example.com")
    extra.setdefault("first_name", username.title())
    return User.objects.create_user(username=username, password=PASSWORD, role=role, **extra)


def make_category(name="Music", **kw):
    return Category.objects.create(name=name, **kw)


def make_event(organizer, category=None, **kw):
    category = category or Category.objects.get_or_create(name="Music")[0]
    start = kw.pop("start_date", timezone.localdate() + dt.timedelta(days=7))
    defaults = dict(
        title="Test Fest", description="A great event", category=category, start_date=start, end_date=kw.pop("end_date", start),
        start_time=dt.time(10, 0), end_time=dt.time(18, 0), venue="Town Hall", city="Bengaluru", state="Karnataka",
        organizer=organizer, contact_email="org@example.com", capacity=10, status=Event.Status.APPROVED,
    )
    defaults.update(kw)
    return Event.objects.create(**defaults)


def image_upload(name="x.png", fmt="PNG", size=(40, 30)):
    buf = io.BytesIO()
    Image.new("RGB", size, "red").save(buf, fmt)
    return SimpleUploadedFile(name, buf.getvalue(), content_type=f"image/{fmt.lower()}")


def event_form_data(category, **kw):
    start = timezone.localdate() + dt.timedelta(days=10)
    data = {
        "title": "Community Garden Day", "category": category.pk, "description": "Plant things together.",
        "start_date": start.isoformat(), "end_date": start.isoformat(), "start_time": "09:00", "end_time": "12:00",
        "venue": "Lalbagh", "city": "Bengaluru", "state": "Karnataka", "contact_email": "me@example.com",
        "capacity": 25, "is_free": "on", "ticket_price": "0",
    }
    data.update(kw)
    return data
