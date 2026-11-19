import datetime as dt
import threading
import uuid

from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.testing import PASSWORD, make_category, make_event, make_user
from events.models import Event
from notifications.models import Notification
from registrations.models import Registration
from registrations.services import RegistrationError, cancel_registration, register_user


class RegBase(TestCase):
    def setUp(self):
        self.org = make_user("org", User.Role.ORGANIZER)
        self.alice = make_user("alice")
        self.bob = make_user("bob")
        self.event = make_event(self.org, capacity=2)

    def login(self, u):
        self.client.login(username=u.username, password=PASSWORD)

    def reg_url(self, ev=None):
        return reverse("registrations:register", args=[(ev or self.event).slug])


class RegisterTests(RegBase):
    def test_register_success_creates_ticket_and_notifications(self):
        self.login(self.alice)
        r = self.client.post(self.reg_url())
        reg = Registration.objects.get(user=self.alice, event=self.event)
        self.assertRedirects(r, reverse("registrations:ticket", args=[reg.ticket_code]))
        self.assertEqual(reg.status, "confirmed")
        self.assertTrue(Notification.objects.filter(user=self.alice, message__contains="registered").exists())
        self.assertTrue(Notification.objects.filter(user=self.org, message__contains="Alice registered").exists())

    def test_requires_login_and_post(self):
        self.assertEqual(self.client.post(self.reg_url()).status_code, 302)
        self.login(self.alice)
        self.assertEqual(self.client.get(self.reg_url()).status_code, 405)
        self.assertEqual(Registration.objects.count(), 0)

    def test_duplicate_registration_prevented(self):
        self.login(self.alice)
        self.client.post(self.reg_url())
        r = self.client.post(self.reg_url(), follow=True)
        self.assertContains(r, "already registered")
        self.assertEqual(Registration.objects.filter(user=self.alice, event=self.event).count(), 1)

    def test_db_unique_constraint_blocks_duplicates(self):
        from django.db import IntegrityError, transaction
        Registration.objects.create(user=self.alice, event=self.event)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Registration.objects.create(user=self.alice, event=self.event)

    def test_capacity_limit_enforced(self):
        self.login(self.alice); self.client.post(self.reg_url())
        self.login(self.bob); self.client.post(self.reg_url())
        carol = make_user("carol")
        self.login(carol)
        r = self.client.post(self.reg_url(), follow=True)
        self.assertContains(r, "full")
        self.assertEqual(Registration.objects.filter(event=self.event, status="confirmed").count(), 2)
        self.assertTrue(Event.objects.get(pk=self.event.pk).is_full)

    def test_cancelled_registration_frees_a_seat_and_can_reregister(self):
        register_user(self.alice, self.event.pk); register_user(self.bob, self.event.pk)
        cancel_registration(self.alice, self.event.pk)
        carol = make_user("carol")
        register_user(carol, self.event.pk)  # takes alice's seat
        with self.assertRaisesMessage(RegistrationError, "full"):
            register_user(self.alice, self.event.pk)

    def test_reregister_after_cancel_reuses_row(self):
        reg = register_user(self.alice, self.event.pk)
        cancel_registration(self.alice, self.event.pk)
        again = register_user(self.alice, self.event.pk)
        self.assertEqual(reg.pk, again.pk)
        self.assertEqual(again.status, "confirmed")
        self.assertEqual(Registration.objects.count(), 1)

    def test_cannot_register_for_unapproved_event(self):
        ev = make_event(self.org, status=Event.Status.PENDING, title="Pending")
        with self.assertRaisesMessage(RegistrationError, "not open"):
            register_user(self.alice, ev.pk)

    def test_cannot_register_for_cancelled_past_or_deadline_passed(self):
        cancelled = make_event(self.org, status=Event.Status.CANCELLED, title="C")
        with self.assertRaises(RegistrationError):
            register_user(self.alice, cancelled.pk)
        past = make_event(self.org, title="P", start_date=timezone.localdate() - dt.timedelta(days=3))
        with self.assertRaisesMessage(RegistrationError, "ended"):
            register_user(self.alice, past.pk)
        late = make_event(self.org, title="L", registration_deadline=timezone.now() - dt.timedelta(hours=1))
        with self.assertRaisesMessage(RegistrationError, "deadline"):
            register_user(self.alice, late.pk)

    def test_organizer_cannot_register_for_own_event(self):
        with self.assertRaisesMessage(RegistrationError, "own event"):
            register_user(self.org, self.event.pk)

    def test_cancel_via_view_and_notifications(self):
        self.login(self.alice)
        self.client.post(self.reg_url())
        r = self.client.post(reverse("registrations:cancel", args=[self.event.slug]))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Registration.objects.get().status, "cancelled")
        self.assertTrue(Notification.objects.filter(user=self.alice, message__contains="cancelled").exists())

    def test_cancel_without_registration_errors(self):
        with self.assertRaises(RegistrationError):
            cancel_registration(self.alice, self.event.pk)

    def test_my_registrations_tabs(self):
        register_user(self.alice, self.event.pk)
        self.login(self.alice)
        tab = lambda name: [r.event for r in self.client.get(reverse("registrations:mine"), {"tab": name}).context["registrations"]]  # noqa: E731
        self.assertEqual(tab("upcoming"), [self.event])
        self.assertEqual(tab("past"), [])
        cancel_registration(self.alice, self.event.pk)
        self.assertEqual(tab("upcoming"), [])
        self.assertEqual(tab("cancelled"), [self.event])

    def test_event_page_shows_registration_state(self):
        self.login(self.alice)
        self.assertContains(self.client.get(self.event.get_absolute_url()), "Register now")
        self.client.post(self.reg_url())
        page = self.client.get(self.event.get_absolute_url())
        self.assertContains(page, "registered for this event")
        self.assertContains(page, "Cancel registration")


class TicketAndCheckinTests(RegBase):
    def setUp(self):
        super().setUp()
        self.reg = register_user(self.alice, self.event.pk)

    def test_only_owner_organizer_or_admin_can_view_ticket(self):
        url = reverse("registrations:ticket", args=[self.reg.ticket_code])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.login(self.bob); self.assertEqual(self.client.get(url).status_code, 403)
        self.login(self.alice); self.assertEqual(self.client.get(url).status_code, 200)
        self.login(self.org); self.assertEqual(self.client.get(url).status_code, 200)
        self.login(make_user("boss", User.Role.ADMIN)); self.assertEqual(self.client.get(url).status_code, 200)

    def test_qr_code_is_png(self):
        self.login(self.alice)
        r = self.client.get(reverse("registrations:ticket_qr", args=[self.reg.ticket_code]))
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertTrue(r.content.startswith(b"\x89PNG"))

    def test_unknown_ticket_404(self):
        self.login(self.alice)
        self.assertEqual(self.client.get(reverse("registrations:ticket", args=[uuid.uuid4()])).status_code, 404)

    def test_organizer_checkin_marks_attendance_once(self):
        self.login(self.org)
        url = reverse("registrations:checkin", args=[self.reg.ticket_code])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url)
        self.reg.refresh_from_db()
        self.assertTrue(self.reg.attended)
        first = self.reg.attended_at
        self.client.post(url)
        self.reg.refresh_from_db()
        self.assertEqual(self.reg.attended_at, first)

    def test_other_organizer_and_attendee_cannot_check_in(self):
        url = reverse("registrations:checkin", args=[self.reg.ticket_code])
        self.login(make_user("org2", User.Role.ORGANIZER)); self.assertEqual(self.client.post(url).status_code, 403)
        self.login(self.alice); self.assertEqual(self.client.post(url).status_code, 403)
        self.reg.refresh_from_db(); self.assertFalse(self.reg.attended)

    def test_cancelled_ticket_cannot_check_in(self):
        cancel_registration(self.alice, self.event.pk)
        self.login(self.org)
        self.client.post(reverse("registrations:checkin", args=[self.reg.ticket_code]))
        self.reg.refresh_from_db(); self.assertFalse(self.reg.attended)


class ConcurrencyNote(TransactionTestCase):
    """Sequential 'race' check: the capacity test above plus this guard on the service layer."""

    def test_last_seat_goes_to_exactly_one_user(self):
        org = make_user("org", User.Role.ORGANIZER)
        ev = make_event(org, capacity=1)
        users = [make_user(f"u{i}") for i in range(3)]
        results = []
        for u in users:
            try:
                register_user(u, ev.pk); results.append("ok")
            except RegistrationError:
                results.append("full")
        self.assertEqual(results.count("ok"), 1)
