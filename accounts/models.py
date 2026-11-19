from django.contrib.auth.models import AbstractUser
from django.core.validators import RegexValidator
from django.db import models


class User(AbstractUser):
    """
    Single user table that also acts as the profile.

    Role-based access control is driven by `role`. Superusers are always
    treated as administrators so `createsuperuser` produces a working admin.
    """

    class Role(models.TextChoices):
        USER = "user", "Attendee"
        ORGANIZER = "organizer", "Event Organizer"
        ADMIN = "admin", "Administrator"

    email = models.EmailField("email address", unique=True)
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.USER, db_index=True)
    phone = models.CharField(
        max_length=15,
        blank=True,
        validators=[RegexValidator(r"^\+?[0-9 \-]{7,15}$", "Enter a valid phone number.")],
    )
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    bio = models.TextField(max_length=500, blank=True)
    avatar = models.ImageField(upload_to="avatars/", blank=True)
    organization_name = models.CharField(max_length=150, blank=True)

    class Meta:
        ordering = ["-date_joined"]

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    # --- role helpers -----------------------------------------------------
    @property
    def is_admin_role(self) -> bool:
        return self.role == self.Role.ADMIN or self.is_superuser

    @property
    def is_organizer(self) -> bool:
        return self.role == self.Role.ORGANIZER

    @property
    def can_manage_events(self) -> bool:
        return self.is_organizer or self.is_admin_role

    @property
    def display_name(self) -> str:
        return self.get_full_name() or self.username

    @property
    def organizer_name(self) -> str:
        return self.organization_name or self.display_name

    def __str__(self) -> str:
        return self.username
