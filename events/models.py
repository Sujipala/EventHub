import datetime as dt
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Count, F, Q
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify

from core.utils import process_image  # noqa: F401  (re-exported for forms)
from .category_images import get_category_image

class Category(models.Model):
    name = models.CharField(max_length=60, unique=True)
    slug = models.SlugField(max_length=70, unique=True, blank=True)
    icon = models.CharField(max_length=40, default="bi-calendar-event", help_text="Bootstrap Icons class, e.g. bi-music-note-beamed")
    description = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "category"
            slug, n = base, 2
            while Category.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug, n = f"{base}-{n}", n + 1
            self.slug = slug
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class EventQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Event.Status.APPROVED)

    def upcoming(self):
        return self.filter(end_date__gte=timezone.localdate())

    def with_counts(self):
        return self.annotate(
            reg_count=Count("registrations", filter=Q(registrations__status="confirmed"), distinct=True),
            fav_count=Count("favorites", distinct=True),
        )

    def popular(self):
        return self.with_counts().order_by("-reg_count", "-fav_count", "-views_count", "start_date")

    def trending(self, days: int = 14):
        """Registrations made recently weigh most, then favourites and page views."""
        since = timezone.now() - dt.timedelta(days=days)
        return (
            self.annotate(
                recent_regs=Count("registrations", filter=Q(registrations__status="confirmed", registrations__created_at__gte=since), distinct=True),
                fav_count=Count("favorites", distinct=True),
                reg_count=Count("registrations", filter=Q(registrations__status="confirmed"), distinct=True),
            )
            .annotate(score=F("recent_regs") * 3 + F("fav_count") * 2 + F("views_count") / 10)
            .order_by("-score", "start_date")
        )


class Event(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField("Event name", max_length=150)
    slug = models.SlugField(max_length=170, unique=True, blank=True, editable=False)
    description = models.TextField(max_length=5000)
    poster = models.ImageField(upload_to="posters/", blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="events")
    is_festival = models.BooleanField("Festival / cultural celebration", default=False, db_index=True)

    start_date = models.DateField()
    end_date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    registration_deadline = models.DateTimeField(null=True, blank=True, help_text="Leave empty to allow registration until the event starts.")

    venue = models.CharField(max_length=200)
    city = models.CharField(max_length=100, db_index=True)
    state = models.CharField(max_length=100)

    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organized_events")
    contact_email = models.EmailField()
    contact_phone = models.CharField(max_length=15, blank=True)

    capacity = models.PositiveIntegerField(help_text="Maximum number of attendees")
    is_free = models.BooleanField(default=True)
    ticket_price = models.DecimalField(max_digits=8, decimal_places=2, default=0, help_text="Informational only - payments are not processed in this app.")

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING, db_index=True)
    rejection_reason = models.CharField(max_length=300, blank=True)
    is_featured = models.BooleanField(default=False, db_index=True)
    views_count = models.PositiveIntegerField(default=0, editable=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = EventQuerySet.as_manager()

    class Meta:
        ordering = ["start_date", "start_time"]
        indexes = [
            models.Index(fields=["status", "start_date"]),
            models.Index(fields=["status", "-created_at"]),
            models.Index(fields=["city", "status"]),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gte=1), name="event_capacity_positive"),
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="event_end_date_after_start"),
            models.CheckConstraint(condition=Q(ticket_price__gte=0), name="event_price_non_negative"),
        ]

    def __str__(self):
        return self.title

    # --- validation -------------------------------------------------------
    def clean(self):
        errors = {}
        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                errors["end_date"] = "End date cannot be before the start date."
            elif self.end_date == self.start_date and self.start_time and self.end_time and self.end_time <= self.start_time:
                errors["end_time"] = "End time must be after the start time."
        if self.registration_deadline and self.start_date and self.start_time:
            if self.registration_deadline > self.start_datetime:
                errors["registration_deadline"] = "Registration deadline must be on or before the event start."
        if self.is_free:
            self.ticket_price = 0
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:140] or "event"
            self.slug = f"{base}-{uuid.uuid4().hex[:6]}"
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("events:detail", kwargs={"slug": self.slug})

    # --- time helpers ----------------------------------------------------
    @property
    def start_datetime(self):
        return timezone.make_aware(dt.datetime.combine(self.start_date, self.start_time))

    @property
    def end_datetime(self):
        return timezone.make_aware(dt.datetime.combine(self.end_date, self.end_time))

    @property
    def effective_deadline(self):
        return self.registration_deadline or self.start_datetime

    @property
    def is_multi_day(self):
        return self.end_date > self.start_date

    @property
    def has_ended(self):
        return self.end_datetime < timezone.now()

    # --- capacity helpers ------------------------------------------------
    @property
    def registered_count(self):
        if hasattr(self, "reg_count"):
            return self.reg_count
        return self.registrations.filter(status="confirmed").count()

    @property
    def spots_left(self):
        return max(self.capacity - self.registered_count, 0)

    @property
    def is_full(self):
        return self.registered_count >= self.capacity

    @property
    def fill_percent(self):
        return min(int(self.registered_count * 100 / self.capacity), 100) if self.capacity else 0

    @property
    def registration_open(self):
        return (
            self.status == self.Status.APPROVED
            and timezone.now() <= self.effective_deadline
            and not self.has_ended
            and not self.is_full
        )

    @property
    def is_published(self):
        return self.status == self.Status.APPROVED

    @property
    def price_label(self):
        return "Free" if self.is_free else f"₹{self.ticket_price:g}"

    @property
    def poster_url(self):
        return self.poster.url if self.poster else ""

    @property
    def category_image_url(self):
        return get_category_image(self)

    def can_be_managed_by(self, user) -> bool:
        return user.is_authenticated and (user.is_admin_role or (user.can_manage_events and self.organizer_id == user.id))


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites")
    event = models.ForeignKey(Event, on_delete=models.CASCADE, related_name="favorites")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "event"], name="unique_favorite_per_user_event")]

    def __str__(self):
        return f"{self.user} ♥ {self.event}"
