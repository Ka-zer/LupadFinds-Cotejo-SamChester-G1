from django.test import Client, TestCase
from django.urls import reverse

from .models import CustomUser

PASSWORD = "Str0ng!Pass-2026"


def make_user(username, role=CustomUser.Role.STUDENT, **extra):
    return CustomUser.objects.create_user(
        username=username, email=f"{username}@cit.edu", password=PASSWORD,
        first_name="Test", last_name="User", role=role, **extra)


def signup_data(**overrides):
    data = {
        "username": "newuser", "first_name": "New", "last_name": "User",
        "email": "newuser@cit.edu", "contact_number": "09171234567",
        "role": "STUDENT", "password1": PASSWORD, "password2": PASSWORD,
    }
    data.update(overrides)
    return data


class RegistrationTests(TestCase):
    def test_valid_signup_creates_user_with_hashed_password(self):
        response = self.client.post(reverse("signup"), signup_data(), follow=True)
        user = CustomUser.objects.get(username="newuser")
        self.assertNotEqual(user.password, PASSWORD)          # hashed
        self.assertTrue(user.check_password(PASSWORD))
        self.assertContains(response, "Account created successfully")

    def test_non_school_email_is_rejected(self):
        response = self.client.post(
            reverse("signup"), signup_data(email="someone@gmail.com"))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(CustomUser.objects.filter(username="newuser").exists())
        self.assertContains(response, "school email")

    def test_duplicate_email_is_rejected_case_insensitively(self):
        make_user("first")
        response = self.client.post(
            reverse("signup"),
            signup_data(username="second", email="FIRST@cit.edu"))
        self.assertFalse(CustomUser.objects.filter(username="second").exists())
        self.assertContains(response, "already exists")

    def test_password_mismatch_is_rejected(self):
        self.client.post(reverse("signup"), signup_data(password2="different"))
        self.assertFalse(CustomUser.objects.filter(username="newuser").exists())

    def test_nobody_can_register_as_admin(self):
        self.client.post(reverse("signup"), signup_data(role="ADMIN"))
        self.assertFalse(CustomUser.objects.filter(username="newuser").exists())


class LoginLogoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("alice")

    def test_valid_login_redirects_to_dashboard(self):
        response = self.client.post(
            reverse("login"), {"username": "alice", "password": PASSWORD})
        self.assertRedirects(response, reverse("dashboard"),
                             fetch_redirect_response=False)

    def test_invalid_login_shows_error_and_no_session(self):
        response = self.client.post(
            reverse("login"), {"username": "alice", "password": "wrong"})
        self.assertContains(response, "Invalid username or password")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)    # still logged in

    def test_logout_post_ends_session(self):
        self.client.force_login(self.user)
        self.client.post(reverse("logout"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_login_ignores_external_next_url(self):
        response = self.client.post(
            reverse("login") + "?next=//evil.example.com/",
            {"username": "alice", "password": PASSWORD})
        self.assertNotIn("evil.example.com", response["Location"])


class ProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = make_user("alice")
        cls.bob = make_user("bob")

    def test_profile_requires_login(self):
        for name in ("profile", "profile_edit"):
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response["Location"])

    def test_user_can_edit_own_profile(self):
        self.client.force_login(self.alice)
        response = self.client.post(reverse("profile_edit"), {
            "first_name": "Alicia", "last_name": "Cruz",
            "email": "alice@cit.edu", "contact_number": "0917"}, follow=True)
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.first_name, "Alicia")
        self.assertContains(response, "Profile updated successfully")

    def test_profile_edit_cannot_touch_another_user(self):
        # Posting extra fields (id/username/role) must not change anyone else.
        self.client.force_login(self.alice)
        self.client.post(reverse("profile_edit"), {
            "first_name": "A", "last_name": "B", "email": "alice@cit.edu",
            "contact_number": "", "id": self.bob.pk, "username": "bob",
            "role": "ADMIN"})
        self.bob.refresh_from_db()
        self.alice.refresh_from_db()
        self.assertEqual(self.bob.first_name, "Test")
        self.assertEqual(self.alice.role, CustomUser.Role.STUDENT)

    def test_profile_rejects_email_used_by_someone_else(self):
        self.client.force_login(self.alice)
        response = self.client.post(reverse("profile_edit"), {
            "first_name": "A", "last_name": "B", "email": "bob@cit.edu",
            "contact_number": ""})
        self.assertContains(response, "already exists")
        self.alice.refresh_from_db()
        self.assertEqual(self.alice.email, "alice@cit.edu")

    def test_profile_post_without_csrf_token_is_blocked(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.alice)
        response = client.post(reverse("profile_edit"), {
            "first_name": "X", "last_name": "Y", "email": "alice@cit.edu"})
        self.assertEqual(response.status_code, 403)