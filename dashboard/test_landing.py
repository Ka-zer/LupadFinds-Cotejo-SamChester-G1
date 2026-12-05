from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser


class LandingPageTests(TestCase):
    def test_anonymous_sees_landing_page(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "landing.html")
        self.assertContains(response, "Start here.")

    def test_logged_in_user_is_sent_to_dashboard(self):
        user = CustomUser.objects.create_user(
            username="lan1", email="lan1@example.com",
            password="Str0ng!Pass-2026", role=CustomUser.Role.STUDENT)
        self.client.force_login(user)
        response = self.client.get(reverse("landing"))
        self.assertRedirects(response, reverse("dashboard"),
                             fetch_redirect_response=False)

    def test_dashboard_still_requires_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])