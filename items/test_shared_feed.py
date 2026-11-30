"""PD2 issue ISS-01: users could not see other users' reports."""
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from items.models import Category, ItemReport, Location


def make_user(username, role=CustomUser.Role.STUDENT):
    return CustomUser.objects.create_user(
        username=username, email=f"{username}@cit.edu",
        password="Str0ng!Pass-2026", role=role)


class SharedFeedTests(TestCase):
    def test_open_reports_of_other_users_are_searchable_but_view_only(self):
        alice, bob = make_user("alice"), make_user("bob")
        report = ItemReport.objects.create(
            user=alice, category=Category.objects.first(),
            location=Location.objects.first(),
            report_type=ItemReport.ReportType.LOST, item_name="Silver ring",
            item_date=timezone.localdate(),
            description="Thin silver ring with an engraving.")
        self.client.force_login(bob)
        self.assertContains(self.client.get(reverse("item_search")), "Silver ring")
        detail = self.client.get(reverse("item_detail", args=[report.pk]))
        self.assertEqual(detail.status_code, 200)
        self.assertNotContains(detail, reverse("lost_update", args=[report.pk]))
        self.assertEqual(
            self.client.get(reverse("lost_update", args=[report.pk])).status_code, 404)