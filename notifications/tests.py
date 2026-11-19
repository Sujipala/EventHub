from django.test import TestCase
from django.urls import reverse

from core.testing import PASSWORD, make_user
from notifications.models import Notification
from notifications.services import notify


class NotificationTests(TestCase):
    def setUp(self):
        self.a, self.b = make_user("a"), make_user("b")
        self.n = notify(self.a, "Hello A", kind="success", link="/events/")
        self.client.login(username="a", password=PASSWORD)

    def test_list_and_unread_badge(self):
        self.assertContains(self.client.get(reverse("notifications:list")), "Hello A")
        self.assertEqual(self.client.get(reverse("notifications:unread_count")).json(), {"count": 1})

    def test_mark_read_redirects_to_safe_link(self):
        r = self.client.post(reverse("notifications:read", args=[self.n.pk]))
        self.assertRedirects(r, "/events/", fetch_redirect_response=False)
        self.n.refresh_from_db(); self.assertTrue(self.n.is_read)

    def test_external_links_are_not_followed(self):
        bad = notify(self.a, "x", link="https://evil.example/phish")
        r = self.client.post(reverse("notifications:read", args=[bad.pk]))
        self.assertRedirects(r, reverse("notifications:list"), fetch_redirect_response=False)

    def test_cannot_touch_other_users_notifications(self):
        other = notify(self.b, "secret")
        self.assertEqual(self.client.post(reverse("notifications:read", args=[other.pk])).status_code, 404)
        self.client.post(reverse("notifications:read_all"))
        other.refresh_from_db(); self.assertFalse(other.is_read)

    def test_mark_all_read(self):
        notify(self.a, "second")
        self.client.post(reverse("notifications:read_all"))
        self.assertFalse(Notification.objects.filter(user=self.a, is_read=False).exists())

    def test_anonymous_redirected(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("notifications:list")).status_code, 302)
