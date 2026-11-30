from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser

Role = CustomUser.Role
HOMES = {
    Role.STUDENT: "student_dashboard",
    Role.STAFF: "staff_dashboard",
    Role.ADMIN: "admin_dashboard",
}


class RoleDashboardTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.users = {
            role: CustomUser.objects.create_user(
                username=role.lower(), email=f"{role.lower()}@cit.edu",
                password="Str0ng!Pass-2026", role=role)
            for role in HOMES}

    def test_dashboards_require_login(self):
        for name in HOMES.values():
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302)
            self.assertIn(reverse("login"), response["Location"])

    def test_root_redirects_each_role_to_its_own_dashboard(self):
        for role, name in HOMES.items():
            self.client.force_login(self.users[role])
            response = self.client.get(reverse("dashboard"))
            self.assertRedirects(response, reverse(name),
                                 fetch_redirect_response=False)

    def test_each_role_can_open_only_its_own_dashboard(self):
        for role, own in HOMES.items():
            self.client.force_login(self.users[role])
            for name in HOMES.values():
                expected = 200 if name == own else 403
                self.assertEqual(
                    self.client.get(reverse(name)).status_code, expected,
                    f"{role} -> {name}")