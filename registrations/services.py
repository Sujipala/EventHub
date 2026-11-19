"""
Business rules for registering/cancelling.

Capacity is enforced inside a transaction with a row lock on the event
(`select_for_update`), so two people cannot grab the last seat at once on PostgreSQL.
"""
from django.db import transaction
from django.utils import timezone

from events.models import Event
from notifications.services import notify

from .models import Registration


class RegistrationError(Exception):
    """Raised with a user-friendly message when a rule is violated."""


@transaction.atomic
def register_user(user, event_id) -> Registration:
    event = Event.objects.select_for_update().get(pk=event_id)

    if event.status != Event.Status.APPROVED:
        raise RegistrationError("This event is not open for registration.")
    if event.organizer_id == user.id:
        raise RegistrationError("You cannot register for your own event.")
    if event.has_ended:
        raise RegistrationError("This event has already ended.")
    if timezone.now() > event.effective_deadline:
        raise RegistrationError("The registration deadline has passed.")

    existing = Registration.objects.filter(user=user, event=event).first()
    if existing and existing.is_confirmed:
        raise RegistrationError("You are already registered for this event.")

    confirmed = Registration.objects.filter(event=event, status=Registration.Status.CONFIRMED).count()
    if confirmed >= event.capacity:
        raise RegistrationError("Sorry, this event is full.")

    if existing:  # re-activate a previously cancelled registration
        existing.status = Registration.Status.CONFIRMED
        existing.cancelled_at = None
        existing.attended, existing.attended_at = False, None
        existing.save()
        reg = existing
    else:
        reg = Registration.objects.create(user=user, event=event)

    notify(user, f'You are registered for "{event.title}". Your ticket is ready!', kind="success", link=f"/registrations/ticket/{reg.ticket_code}/")
    if event.organizer_id != user.id:
        notify(event.organizer, f'{user.display_name} registered for "{event.title}" ({confirmed + 1}/{event.capacity}).', kind="info", link=f"/manage/events/{event.slug}/attendees/")
    return reg


@transaction.atomic
def cancel_registration(user, event_id) -> Registration:
    event = Event.objects.select_for_update().get(pk=event_id)
    reg = Registration.objects.filter(user=user, event=event, status=Registration.Status.CONFIRMED).first()
    if not reg:
        raise RegistrationError("You do not have an active registration for this event.")
    if event.has_ended:
        raise RegistrationError("You cannot cancel a registration for a past event.")
    reg.status = Registration.Status.CANCELLED
    reg.cancelled_at = timezone.now()
    reg.save(update_fields=["status", "cancelled_at"])
    notify(user, f'Your registration for "{event.title}" has been cancelled.', kind="warning", link=event.get_absolute_url())
    notify(event.organizer, f'{user.display_name} cancelled their registration for "{event.title}".', kind="info", link=f"/manage/events/{event.slug}/attendees/")
    return reg
