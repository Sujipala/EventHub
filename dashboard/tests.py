from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.testing import PASSWORD, make_category, make_event, make_user
from events.models import Category, Event
from notifications.models import Notification
from registrations.models import Registration


class DashBase(TestCase):
    def setUp(self):
        self.cat = make_category("Music")
        self.org = make_user("org", User.Role.ORGANIZER)
        self.org2 = make_user("org2", User.Role.ORGANIZER)
        self.admin = make_user("boss", User.Role.ADMIN)
        self.alice = make_user("alice")

    def login(self, u):
        self.client.login(username=u.username, password=PASSWORD)


class OrganizerDashboardTests(DashBase):
    def test_stats_reflect_events_and_registrations(self):
        e1 = make_event(self.org, title="A")
        make_event(self.org, title="B", status=Event.Status.PENDING)
        make_event(self.org, title="C", status=Event.Status.REJECTED)
        make_event(self.org2, title="Not mine")
        Registration.objects.create(user=self.alice, event=e1)
        self.login(self.org)
        stats = self.client.get(reverse("dashboard:organizer")).context["stats"]
        self.assertEqual((stats["total"], stats["pending"], stats["approved"], stats["rejected"], stats["registrations"]), (3, 1, 1, 1, 1))

    def test_attendee_list_scoped_to_owner(self):
        ev = make_event(self.org)
        Registration.objects.create(user=self.alice, event=ev)
        self.login(self.org2)
        self.assertEqual(self.client.get(reverse("dashboard:attendees", args=[ev.slug])).status_code, 404)
        self.login(self.org)
        self.assertContains(self.client.get(reverse("dashboard:attendees", args=[ev.slug])), "alice")
        self.assertContains(self.client.get(reverse("dashboard:attendees", args=[ev.slug]), {"q": "ali"}), "alice")
        self.assertNotContains(self.client.get(reverse("dashboard:attendees", args=[ev.slug]), {"q": "zzz"}), "@alice")

    def test_toggle_attendance_and_remove_registration(self):
        ev = make_event(self.org)
        reg = Registration.objects.create(user=self.alice, event=ev)
        self.login(self.org2)
        self.assertEqual(self.client.post(reverse("dashboard:toggle_attendance", args=[reg.pk])).status_code, 404)
        self.login(self.org)
        self.client.post(reverse("dashboard:toggle_attendance", args=[reg.pk]))
        reg.refresh_from_db(); self.assertTrue(reg.attended)
        self.client.post(reverse("dashboard:remove_registration", args=[reg.pk]))
        reg.refresh_from_db(); self.assertEqual(reg.status, "cancelled")
        self.assertTrue(Notification.objects.filter(user=self.alice, message__contains="cancelled by the organizer").exists())

    def test_csv_export_and_formula_injection_guard(self):
        evil = make_user("evil", first_name="=HYPERLINK(1)")
        ev = make_event(self.org)
        Registration.objects.create(user=evil, event=ev)
        self.login(self.org)
        r = self.client.get(reverse("dashboard:export_attendees", args=[ev.slug]))
        self.assertEqual(r["Content-Type"], "text/csv")
        body = r.content.decode()
        self.assertIn("'=HYPERLINK(1)", body)
        self.assertNotIn(",=HYPERLINK", body)


class AdminDashboardTests(DashBase):
    def test_overview_stats(self):
        make_event(self.org, status=Event.Status.PENDING)
        self.login(self.admin)
        r = self.client.get(reverse("dashboard:admin_overview"))
        self.assertEqual(r.context["stats"]["pending"], 1)
        self.assertEqual(r.context["stats"]["organizers"], 2)

    def test_all_admin_pages_render(self):
        make_event(self.org)
        self.login(self.admin)
        for name in ("admin_events", "admin_users", "admin_categories", "category_create", "admin_registrations"):
            self.assertEqual(self.client.get(reverse(f"dashboard:{name}")).status_code, 200, name)

    def test_event_filtering_in_admin_list(self):
        make_event(self.org, title="Pending One", status=Event.Status.PENDING)
        make_event(self.org, title="Live One")
        self.login(self.admin)
        r = self.client.get(reverse("dashboard:admin_events"), {"status": "pending"})
        self.assertContains(r, "Pending One"); self.assertNotContains(r, "Live One")

    def test_admin_can_change_roles_and_deactivate(self):
        self.login(self.admin)
        self.client.post(reverse("dashboard:user_role", args=[self.alice.pk]), {"role": "organizer"})
        self.alice.refresh_from_db(); self.assertTrue(self.alice.is_organizer)
        self.client.post(reverse("dashboard:user_toggle", args=[self.alice.pk]))
        self.alice.refresh_from_db(); self.assertFalse(self.alice.is_active)

    def test_admin_cannot_demote_or_deactivate_self_or_touch_superuser(self):
        su = User.objects.create_superuser("root", "root@example.com", PASSWORD)
        self.login(self.admin)
        self.client.post(reverse("dashboard:user_role", args=[self.admin.pk]), {"role": "user"})
        self.client.post(reverse("dashboard:user_toggle", args=[self.admin.pk]))
        self.client.post(reverse("dashboard:user_toggle", args=[su.pk]))
        self.admin.refresh_from_db(); su.refresh_from_db()
        self.assertEqual(self.admin.role, "admin"); self.assertTrue(self.admin.is_active); self.assertTrue(su.is_active)

    def test_invalid_role_ignored(self):
        self.login(self.admin)
        self.client.post(reverse("dashboard:user_role", args=[self.alice.pk]), {"role": "superhacker"})
        self.alice.refresh_from_db(); self.assertEqual(self.alice.role, "user")

    def test_category_crud_and_protection(self):
        self.login(self.admin)
        self.client.post(reverse("dashboard:category_create"), {"name": "Dance", "icon": "bi-stars", "description": "d", "is_active": "on"})
        cat = Category.objects.get(name="Dance"); self.assertEqual(cat.slug, "dance")
        self.client.post(reverse("dashboard:category_edit", args=[cat.pk]), {"name": "Dance & Theatre", "icon": "bi-stars", "is_active": "on"})
        cat.refresh_from_db(); self.assertEqual(cat.name, "Dance & Theatre")
        self.client.post(reverse("dashboard:category_delete", args=[cat.pk]))
        self.assertFalse(Category.objects.filter(pk=cat.pk).exists())
        # a category that has events cannot be deleted
        make_event(self.org); self.client.post(reverse("dashboard:category_delete", args=[self.cat.pk]))
        self.assertTrue(Category.objects.filter(pk=self.cat.pk).exists())

    def test_feature_toggle_and_admin_delete(self):
        ev = make_event(self.org)
        self.login(self.admin)
        self.client.post(reverse("dashboard:event_feature", args=[ev.slug]))
        ev.refresh_from_db(); self.assertTrue(ev.is_featured)
        self.client.post(reverse("events:delete", args=[ev.slug]))
        self.assertFalse(Event.objects.filter(pk=ev.pk).exists())

    def test_organizer_and_user_blocked_from_admin_actions(self):
        for u in (self.org, self.alice):
            self.login(u)
            for name in ("admin_users", "admin_events", "admin_categories", "admin_registrations", "admin_overview"):
                self.assertEqual(self.client.get(reverse(f"dashboard:{name}")).status_code, 403)
            self.assertEqual(self.client.post(reverse("dashboard:user_role", args=[self.alice.pk]), {"role": "admin"}).status_code, 403)
        self.alice.refresh_from_db(); self.assertEqual(self.alice.role, "user")

    def test_next_param_cannot_redirect_offsite(self):
        ev = make_event(self.org, status=Event.Status.PENDING)
        self.login(self.admin)
        r = self.client.post(reverse("dashboard:event_approve", args=[ev.slug]), {"next": "https://evil.example"})
        self.assertRedirects(r, reverse("dashboard:admin_events"), fetch_redirect_response=False)


class PlatformTests(TestCase):
    def test_pwa_assets(self):
        m = self.client.get("/manifest.webmanifest").json()
        self.assertEqual(m["display"], "standalone")
        sw = self.client.get("/sw.js")
        self.assertEqual(sw["Content-Type"], "application/javascript")
        self.assertEqual(self.client.get("/offline/").status_code, 200)

    def test_custom_404(self):
        self.assertContains(self.client.get("/does-not-exist/"), "Page not found", status_code=404)

    def test_csrf_enforced(self):
        from django.test import Client
        c = Client(enforce_csrf_checks=True)
        make_user("u")
        r = c.post(reverse("accounts:login"), {"username": "u", "password": PASSWORD})
        self.assertEqual(r.status_code, 403)

    def test_security_headers(self):
        r = self.client.get("/")
        self.assertEqual(r["X-Frame-Options"], "DENY")
        self.assertEqual(r["X-Content-Type-Options"], "nosniff")
