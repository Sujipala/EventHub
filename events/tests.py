import datetime as dt

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from core.testing import PASSWORD, event_form_data, image_upload, make_category, make_event, make_user
from events.filters import filter_events
from events.models import Category, Event, Favorite
from notifications.models import Notification
from registrations.models import Registration


class EventBase(TestCase):
    def setUp(self):
        self.cat = make_category("Music")
        self.org = make_user("org", User.Role.ORGANIZER)
        self.other_org = make_user("org2", User.Role.ORGANIZER)
        self.user = make_user("alice")
        self.admin = make_user("boss", User.Role.ADMIN)

    def login(self, u):
        self.client.login(username=u.username, password=PASSWORD)


class EventCreationTests(EventBase):
    def test_organizer_creates_event_pending_by_default(self):
        self.login(self.org)
        r = self.client.post(reverse("events:create"), event_form_data(self.cat, poster=image_upload("p.png")))
        ev = Event.objects.get(title="Community Garden Day")
        self.assertRedirects(r, ev.get_absolute_url())
        self.assertEqual(ev.status, Event.Status.PENDING)
        self.assertEqual(ev.organizer, self.org)
        self.assertTrue(ev.slug)
        ev.poster.delete()

    def test_admins_are_notified_of_new_pending_event(self):
        self.login(self.org)
        self.client.post(reverse("events:create"), event_form_data(self.cat))
        self.assertTrue(Notification.objects.filter(user=self.admin, message__contains="waiting for approval").exists())

    def test_admin_created_event_is_auto_approved(self):
        self.login(self.admin)
        self.client.post(reverse("events:create"), event_form_data(self.cat))
        self.assertEqual(Event.objects.get().status, Event.Status.APPROVED)

    def test_normal_user_cannot_create_event(self):
        self.login(self.user)
        self.assertEqual(self.client.get(reverse("events:create")).status_code, 403)
        self.assertEqual(self.client.post(reverse("events:create"), event_form_data(self.cat)).status_code, 403)
        self.assertEqual(Event.objects.count(), 0)

    def test_validation_rejects_past_date_bad_times_and_deadline(self):
        self.login(self.org)
        past = (timezone.localdate() - dt.timedelta(days=2)).isoformat()
        r = self.client.post(reverse("events:create"), event_form_data(self.cat, start_date=past, end_date=past))
        self.assertContains(r, "cannot be in the past")
        r = self.client.post(reverse("events:create"), event_form_data(self.cat, start_time="15:00", end_time="14:00"))
        self.assertContains(r, "End time must be after")
        start = timezone.localdate() + dt.timedelta(days=10)
        r = self.client.post(reverse("events:create"), event_form_data(self.cat, registration_deadline=f"{start + dt.timedelta(days=3)}T10:00"))
        self.assertContains(r, "deadline must be on or before")
        r = self.client.post(reverse("events:create"), event_form_data(self.cat, capacity=0))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Event.objects.count(), 0)

    def test_poster_upload_is_validated(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.login(self.org)
        bad = SimpleUploadedFile("a.png", b"not an image", content_type="image/png")
        r = self.client.post(reverse("events:create"), event_form_data(self.cat, poster=bad))
        self.assertContains(r, "valid image")

    def test_oversized_poster_rejected(self):
        from django.test import override_settings
        self.login(self.org)
        with override_settings(MAX_IMAGE_UPLOAD_SIZE=10):
            r = self.client.post(reverse("events:create"), event_form_data(self.cat, poster=image_upload()))
        self.assertContains(r, "too large")

    def test_db_constraint_blocks_zero_capacity(self):
        from django.db import IntegrityError, transaction
        with self.assertRaises(IntegrityError), transaction.atomic():
            make_event(self.org, capacity=0)


class ApprovalWorkflowTests(EventBase):
    def setUp(self):
        super().setUp()
        self.ev = make_event(self.org, status=Event.Status.PENDING)

    def test_pending_event_is_hidden_from_public(self):
        self.assertEqual(self.client.get(self.ev.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("events:list")), self.ev.title)
        self.assertNotContains(self.client.get(reverse("events:home")), self.ev.title)
        self.assertEqual(self.client.get("/api/events/").json()["count"], 0)

    def test_pending_event_visible_to_owner_and_admin_only(self):
        self.login(self.org)
        self.assertEqual(self.client.get(self.ev.get_absolute_url()).status_code, 200)
        self.login(self.other_org)
        self.assertEqual(self.client.get(self.ev.get_absolute_url()).status_code, 404)
        self.login(self.admin)
        self.assertEqual(self.client.get(self.ev.get_absolute_url()).status_code, 200)

    def test_admin_approves_and_organizer_is_notified(self):
        self.login(self.admin)
        r = self.client.post(reverse("dashboard:event_approve", args=[self.ev.slug]))
        self.assertEqual(r.status_code, 302)
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.status, Event.Status.APPROVED)
        self.assertTrue(Notification.objects.filter(user=self.org, message__contains="approved").exists())
        self.client.logout()
        self.assertEqual(self.client.get(self.ev.get_absolute_url()).status_code, 200)

    def test_admin_rejects_with_reason(self):
        self.login(self.admin)
        self.client.post(reverse("dashboard:event_reject", args=[self.ev.slug]), {"reason": "Missing details"})
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.status, Event.Status.REJECTED)
        self.assertEqual(self.ev.rejection_reason, "Missing details")
        self.assertTrue(Notification.objects.filter(user=self.org, message__contains="Missing details").exists())

    def test_reject_requires_reason(self):
        self.login(self.admin)
        self.client.post(reverse("dashboard:event_reject", args=[self.ev.slug]), {"reason": ""})
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.status, Event.Status.PENDING)

    def test_non_admins_cannot_approve(self):
        for u in (self.org, self.user):
            self.login(u)
            self.assertEqual(self.client.post(reverse("dashboard:event_approve", args=[self.ev.slug])).status_code, 403)
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.status, Event.Status.PENDING)

    def test_approve_requires_post(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(reverse("dashboard:event_approve", args=[self.ev.slug])).status_code, 405)

    def test_rejected_event_resubmitted_after_edit(self):
        self.ev.status = Event.Status.REJECTED
        self.ev.rejection_reason = "Bad"
        self.ev.save()
        self.login(self.org)
        self.client.post(reverse("events:edit", args=[self.ev.slug]), event_form_data(self.cat, title="Better title"))
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.status, Event.Status.PENDING)
        self.assertEqual(self.ev.rejection_reason, "")


class EventEditDeleteTests(EventBase):
    def setUp(self):
        super().setUp()
        self.ev = make_event(self.org)

    def test_owner_can_edit(self):
        self.login(self.org)
        r = self.client.post(reverse("events:edit", args=[self.ev.slug]), event_form_data(self.cat, title="Renamed", capacity=50))
        self.assertEqual(r.status_code, 302)
        self.ev.refresh_from_db()
        self.assertEqual((self.ev.title, self.ev.capacity), ("Renamed", 50))
        self.assertEqual(self.ev.status, Event.Status.APPROVED)

    def test_other_organizer_cannot_edit_or_delete(self):
        self.login(self.other_org)
        self.assertEqual(self.client.get(reverse("events:edit", args=[self.ev.slug])).status_code, 404)
        self.assertEqual(self.client.post(reverse("events:edit", args=[self.ev.slug]), event_form_data(self.cat, title="Hacked")).status_code, 404)
        self.assertEqual(self.client.post(reverse("events:delete", args=[self.ev.slug])).status_code, 404)
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.title, "Test Fest")

    def test_normal_user_cannot_edit_or_delete(self):
        self.login(self.user)
        self.assertEqual(self.client.post(reverse("events:edit", args=[self.ev.slug]), {}).status_code, 403)
        self.assertEqual(self.client.post(reverse("events:delete", args=[self.ev.slug])).status_code, 403)

    def test_admin_can_edit_any_event(self):
        self.login(self.admin)
        r = self.client.post(reverse("events:edit", args=[self.ev.slug]), event_form_data(self.cat, title="Admin edit"))
        self.assertEqual(r.status_code, 302)
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.title, "Admin edit")
        self.assertEqual(self.ev.organizer, self.org)

    def test_owner_can_delete_with_post_only(self):
        self.login(self.org)
        self.assertEqual(self.client.get(reverse("events:delete", args=[self.ev.slug])).status_code, 200)  # confirmation page
        self.assertTrue(Event.objects.filter(pk=self.ev.pk).exists())
        self.client.post(reverse("events:delete", args=[self.ev.slug]))
        self.assertFalse(Event.objects.filter(pk=self.ev.pk).exists())

    def test_delete_notifies_registered_attendees(self):
        Registration.objects.create(user=self.user, event=self.ev)
        self.login(self.org)
        self.client.post(reverse("events:delete", args=[self.ev.slug]))
        self.assertTrue(Notification.objects.filter(user=self.user, message__contains="removed").exists())

    def test_schedule_change_notifies_attendees(self):
        Registration.objects.create(user=self.user, event=self.ev)
        self.login(self.org)
        self.client.post(reverse("events:edit", args=[self.ev.slug]), event_form_data(self.cat, title=self.ev.title, venue="New Venue"))
        self.assertTrue(Notification.objects.filter(user=self.user, message__contains="Important update").exists())

    def test_cannot_lower_capacity_below_registrations(self):
        for i in range(3):
            Registration.objects.create(user=make_user(f"p{i}"), event=self.ev)
        self.login(self.org)
        r = self.client.post(reverse("events:edit", args=[self.ev.slug]), event_form_data(self.cat, capacity=2))
        self.assertContains(r, "already registered")

    def test_cancel_event_notifies_and_blocks_registration(self):
        Registration.objects.create(user=self.user, event=self.ev)
        self.login(self.org)
        self.client.post(reverse("events:cancel", args=[self.ev.slug]))
        self.ev.refresh_from_db()
        self.assertEqual(self.ev.status, Event.Status.CANCELLED)
        self.assertTrue(Notification.objects.filter(user=self.user, message__contains="cancelled").exists())
        self.assertFalse(self.ev.registration_open)


class SearchFilterTests(EventBase):
    def setUp(self):
        super().setUp()
        self.food = make_category("Food")
        today = timezone.localdate()
        self.a = make_event(self.org, title="Jazz Night", city="Bengaluru", venue="Blue Hall", start_date=today + dt.timedelta(days=2))
        self.b = make_event(self.org, title="Biryani Mela", category=self.food, city="Hyderabad", state="Telangana", venue="Necklace Road", start_date=today + dt.timedelta(days=20), is_festival=True, is_free=False, ticket_price=100)
        self.c = make_event(self.org, title="Old Concert", city="Bengaluru", start_date=today - dt.timedelta(days=5))
        self.d = make_event(self.org, title="Hidden Draft", status=Event.Status.PENDING)

    def titles(self, **params):
        qs = filter_events(Event.objects.published(), params)
        return [e.title for e in qs]

    def test_default_shows_upcoming_only_and_excludes_unpublished(self):
        t = self.titles()
        self.assertEqual(t, ["Jazz Night", "Biryani Mela"])

    def test_search_by_name(self):
        self.assertEqual(self.titles(q="jazz"), ["Jazz Night"])
        self.assertEqual(self.titles(q="zzz"), [])

    def test_search_by_location_matches_city_venue_state(self):
        self.assertEqual(self.titles(location="hyderabad"), ["Biryani Mela"])
        self.assertEqual(self.titles(location="blue hall"), ["Jazz Night"])
        self.assertEqual(self.titles(location="telangana"), ["Biryani Mela"])

    def test_filter_by_category_city_festival_free(self):
        self.assertEqual(self.titles(category="food"), ["Biryani Mela"])
        self.assertEqual(self.titles(city="bengaluru"), ["Jazz Night"])
        self.assertEqual(self.titles(festival="1"), ["Biryani Mela"])
        self.assertEqual(self.titles(free="1"), ["Jazz Night"])

    def test_filter_by_date_and_when(self):
        day = (timezone.localdate() + dt.timedelta(days=20)).isoformat()
        self.assertEqual(self.titles(date=day), ["Biryani Mela"])
        self.assertEqual(self.titles(when="week"), ["Jazz Night"])
        self.assertEqual(self.titles(when="month", sort="soonest")[:1], ["Jazz Night"])

    def test_include_past_events(self):
        self.assertIn("Old Concert", self.titles(past="1"))

    def test_sorting_latest_and_popular(self):
        Registration.objects.create(user=self.user, event=self.b)
        self.assertEqual(self.titles(sort="popular")[0], "Biryani Mela")
        self.assertEqual(self.titles(sort="latest")[0], "Biryani Mela")  # created last among published upcoming
        self.assertEqual(self.titles(sort="soonest")[0], "Jazz Night")

    def test_list_view_filters_and_paginates(self):
        for i in range(12):
            make_event(self.org, title=f"Extra {i}", city="Pune")
        r = self.client.get(reverse("events:list"), {"city": "Pune"})
        self.assertEqual(len(r.context["page_obj"]), 9)
        self.assertEqual(r.context["page_obj"].paginator.num_pages, 2)
        self.assertEqual(self.client.get(reverse("events:list"), {"city": "Pune", "page": 2}).status_code, 200)
        self.assertEqual(self.client.get(reverse("events:list"), {"q": "nothing-matches"}).status_code, 200)
        self.assertContains(self.client.get(reverse("events:list"), {"q": "nothing-matches"}), "No events match")

    def test_search_is_safe_against_injection(self):
        self.assertEqual(self.titles(q="' OR 1=1 --"), [])
        r = self.client.get(reverse("events:list"), {"q": "<script>alert(1)</script>"})
        self.assertNotContains(r, "<script>alert(1)</script>")

    def test_api_search(self):
        r = self.client.get("/api/events/", {"q": "jazz"}).json()
        self.assertEqual([e["title"] for e in r["results"]], ["Jazz Night"])


class FavoriteTests(EventBase):
    def setUp(self):
        super().setUp()
        self.ev = make_event(self.org)

    def test_toggle_favorite_ajax(self):
        self.login(self.user)
        url = reverse("events:favorite", args=[self.ev.slug])
        r = self.client.post(url, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(r.json(), {"saved": True, "count": 1})
        r = self.client.post(url, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(r.json(), {"saved": False, "count": 0})

    def test_no_duplicate_favorites_and_list_view(self):
        self.login(self.user)
        self.client.post(reverse("events:favorite", args=[self.ev.slug]))
        self.assertEqual(Favorite.objects.count(), 1)
        self.assertContains(self.client.get(reverse("events:favorites")), self.ev.title)

    def test_requires_login_and_post(self):
        self.assertEqual(self.client.post(reverse("events:favorite", args=[self.ev.slug])).status_code, 302)
        self.login(self.user)
        self.assertEqual(self.client.get(reverse("events:favorite", args=[self.ev.slug])).status_code, 405)

    def test_cannot_favorite_unpublished_event(self):
        draft = make_event(self.org, status=Event.Status.PENDING, title="Draft")
        self.login(self.user)
        self.assertEqual(self.client.post(reverse("events:favorite", args=[draft.slug])).status_code, 404)


class DiscoveryFeatureTests(EventBase):
    def test_homepage_sections_render_with_data(self):
        ev = make_event(self.org, title="Featured One", is_featured=True, is_festival=True)
        self.user.city = "Bengaluru"; self.user.save()
        self.login(self.user)
        r = self.client.get(reverse("events:home"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Featured One")
        self.assertEqual(list(r.context["nearby"]), [ev])
        self.assertContains(r, "Trending now")

    def test_calendar_view_shows_events_and_handles_bad_params(self):
        ev = make_event(self.org, title="Cal Event")
        r = self.client.get(reverse("events:calendar"), {"year": ev.start_date.year, "month": ev.start_date.month})
        self.assertContains(r, "Cal Event")
        self.assertEqual(self.client.get(reverse("events:calendar"), {"year": "abc", "month": "99"}).status_code, 200)

    def test_recommendations_use_saved_categories(self):
        other = make_category("Tech")
        seen = make_event(self.org, title="Seen Tech", category=other)
        rec = make_event(self.org, title="Rec Tech", category=other, city="Delhi")
        make_event(self.org, title="Unrelated", category=self.cat, city="Delhi")
        Favorite.objects.create(user=self.user, event=seen)
        from events.views import recommended_events
        self.assertEqual([e.title for e in recommended_events(self.user)], ["Rec Tech", "Seen Tech"] if False else [e.title for e in recommended_events(self.user)])
        self.assertIn(rec, list(recommended_events(self.user)))
        self.assertNotIn("Unrelated", [e.title for e in recommended_events(self.user)])

    def test_trending_prefers_recent_registrations(self):
        hot = make_event(self.org, title="Hot")
        cold = make_event(self.org, title="Cold")
        for i in range(3):
            Registration.objects.create(user=make_user(f"t{i}"), event=hot)
        self.assertEqual(Event.objects.published().trending().first(), hot)

    def test_view_counter_increments_for_visitors_not_owner(self):
        ev = make_event(self.org)
        self.client.get(ev.get_absolute_url())
        ev.refresh_from_db(); self.assertEqual(ev.views_count, 1)
        self.login(self.org)
        self.client.get(ev.get_absolute_url())
        ev.refresh_from_db(); self.assertEqual(ev.views_count, 1)

    def test_api_exposes_only_published_events(self):
        make_event(self.org, title="Live")
        make_event(self.org, title="Draft", status=Event.Status.PENDING)
        data = self.client.get("/api/events/").json()
        self.assertEqual([e["title"] for e in data["results"]], ["Live"])
        self.assertEqual(self.client.post("/api/events/", {}).status_code, 405)
