from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from core.testing import PASSWORD, image_upload, make_user


class RegistrationTests(TestCase):
    def payload(self, **kw):
        data = {"username": "newbie", "first_name": "New", "last_name": "Bie", "email": "newbie@example.com", "city": "Mysuru", "state": "Karnataka",
                "account_type": "user", "password1": PASSWORD, "password2": PASSWORD}
        data.update(kw)
        return data

    def test_register_creates_user_with_hashed_password_and_logs_in(self):
        r = self.client.post(reverse("accounts:register"), self.payload())
        self.assertRedirects(r, reverse("events:home"))
        u = User.objects.get(username="newbie")
        self.assertNotEqual(u.password, PASSWORD)
        self.assertTrue(u.password.startswith("pbkdf2_"))
        self.assertEqual(u.role, User.Role.USER)
        self.assertEqual(int(self.client.session["_auth_user_id"]), u.pk)

    def test_register_as_organizer(self):
        self.client.post(reverse("accounts:register"), self.payload(account_type="organizer", organization_name="Club X"))
        u = User.objects.get(username="newbie")
        self.assertTrue(u.is_organizer)
        self.assertEqual(u.organization_name, "Club X")

    def test_cannot_self_register_as_admin(self):
        r = self.client.post(reverse("accounts:register"), self.payload(account_type="admin"))
        self.assertEqual(r.status_code, 200)  # form invalid: not a valid choice
        self.assertFalse(User.objects.filter(username="newbie").exists())

    def test_duplicate_email_rejected_case_insensitively(self):
        make_user("existing", email="taken@example.com")
        r = self.client.post(reverse("accounts:register"), self.payload(email="TAKEN@example.com"))
        self.assertContains(r, "already exists")

    def test_weak_password_rejected(self):
        r = self.client.post(reverse("accounts:register"), self.payload(password1="12345678", password2="12345678"))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(username="newbie").exists())


class LoginLogoutTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")

    def test_login_with_username(self):
        r = self.client.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD})
        self.assertRedirects(r, reverse("events:home"))

    def test_login_with_email(self):
        r = self.client.post(reverse("accounts:login"), {"username": "ALICE@example.com", "password": PASSWORD})
        self.assertEqual(r.status_code, 302)

    def test_wrong_password_fails(self):
        r = self.client.post(reverse("accounts:login"), {"username": "alice", "password": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save()
        r = self.client.post(reverse("accounts:login"), {"username": "alice", "password": PASSWORD})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post_and_clears_session(self):
        self.client.login(username="alice", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_open_redirect_is_blocked(self):
        r = self.client.post(reverse("accounts:login") + "?next=https://evil.example/", {"username": "alice", "password": PASSWORD, "next": "https://evil.example/"})
        self.assertRedirects(r, reverse("events:home"), fetch_redirect_response=False)


class ProfileTests(TestCase):
    def setUp(self):
        self.user = make_user("alice")
        self.client.login(username="alice", password=PASSWORD)

    def test_profile_requires_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 302)

    def test_update_profile_and_avatar_upload(self):
        r = self.client.post(reverse("accounts:profile_edit"), {"first_name": "Alice", "last_name": "L", "email": "alice@example.com", "city": "Pune", "state": "MH", "avatar": image_upload("me.png")})
        self.assertRedirects(r, reverse("accounts:profile"))
        self.user.refresh_from_db()
        self.assertEqual(self.user.city, "Pune")
        self.assertTrue(self.user.avatar.name.endswith(".jpg"))  # re-encoded & renamed
        self.user.avatar.delete()

    def test_fake_image_rejected(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        bad = SimpleUploadedFile("evil.png", b"<?php echo 1; ?>", content_type="image/png")
        r = self.client.post(reverse("accounts:profile_edit"), {"first_name": "A", "last_name": "L", "email": "alice@example.com", "avatar": bad})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "valid image")

    def test_email_must_stay_unique(self):
        make_user("bob", email="bob@example.com")
        r = self.client.post(reverse("accounts:profile_edit"), {"first_name": "A", "last_name": "L", "email": "bob@example.com"})
        self.assertContains(r, "used by another account")


class RolePermissionTests(TestCase):
    def test_superuser_is_always_admin_role(self):
        su = User.objects.create_superuser("root", "root@example.com", PASSWORD)
        self.assertEqual(su.role, User.Role.ADMIN)
        self.assertTrue(su.is_admin_role and su.can_manage_events)

    def test_role_helpers(self):
        self.assertFalse(make_user("a").can_manage_events)
        self.assertTrue(make_user("o", User.Role.ORGANIZER).can_manage_events)
        self.assertTrue(make_user("ad", User.Role.ADMIN).is_admin_role)

    def test_dashboard_access_by_role(self):
        make_user("u"); make_user("o", User.Role.ORGANIZER); make_user("ad", User.Role.ADMIN)
        self.client.login(username="u", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("dashboard:organizer")).status_code, 403)
        self.assertEqual(self.client.get(reverse("dashboard:admin_overview")).status_code, 403)
        self.client.login(username="o", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("dashboard:organizer")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:admin_overview")).status_code, 403)
        self.client.login(username="ad", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("dashboard:admin_overview")).status_code, 200)

    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse("dashboard:organizer"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("accounts:login"), r.url)
