import uuid

from django.conf import settings
from django.db import models


class Registration(models.Model):
    class Status(models.TextChoices):
        CONFIRMED = "confirmed", "Confirmed"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="registrations")
    event = models.ForeignKey("events.Event", on_delete=models.CASCADE, related_name="registrations")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.CONFIRMED, db_index=True)
    ticket_code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    attended = models.BooleanField(default=False)
    attended_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One row per (user, event): a cancelled registration is re-activated rather than duplicated.
            models.UniqueConstraint(fields=["user", "event"], name="unique_registration_per_user_event"),
        ]
        indexes = [models.Index(fields=["event", "status"]), models.Index(fields=["user", "status"])]

    def __str__(self):
        return f"{self.user} -> {self.event} ({self.status})"

    @property
    def is_confirmed(self):
        return self.status == self.Status.CONFIRMED
