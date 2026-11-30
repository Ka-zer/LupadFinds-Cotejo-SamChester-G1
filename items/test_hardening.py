"""PD3 hardening tests for the core feature (Report Lost Item) and error pages."""
from datetime import timedelta
from unittest import mock

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from .models import Category, ItemReport, Location

Role = CustomUser.Role


def make_user(username, role=Role.STUDENT):
    return CustomUser.objects.create_user(
        username=username, email=f"{username}@cit.edu",
        password="Str0ng!Pass-2026", role=role)


class LostReportHardeningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.alice = make_user("alice")
        cls.bob = make_user("bob")
        cls.staff = make_user("staffer", Role.STAFF)
        cls.admin = make_user("boss", Role.ADMIN)
        cls.category = Category.objects.first()
        cls.location = Location.objects.first()
        cls.today = timezone.localdate()

    def payload(self, **overrides):
        data = {
            "item_name": "Black wallet", "category": self.category.pk,
            "location": self.location.pk,
            "item_date": self.today.isoformat(),
            "description": "Black leather wallet with a student ID inside.",
        }
        data.update(overrides)
        return data

    def make_report(self, user=None, **kwargs):
        defaults = dict(
            user=user or self.alice, category=self.category,
            location=self.location, report_type=ItemReport.ReportType.LOST,
            item_name="Blue bottle", item_date=self.today,
            description="Blue metal water bottle with stickers.")
        defaults.update(kwargs)
        return ItemReport.objects.create(**defaults)

    # ---- valid input -------------------------------------------------
    def test_valid_report_is_saved_with_success_message(self):
        self.client.force_login(self.alice)
        response = self.client.post(
            reverse("lost_create"), self.payload(), follow=True)
        report = ItemReport.objects.get(item_name="Black wallet")
        self.assertEqual(report.user, self.alice)
        self.assertEqual(report.report_type, ItemReport.ReportType.LOST)
        self.assertEqual(report.status, ItemReport.Status.OPEN)
        self.assertContains(response, "Lost item reported successfully")

    def test_post_redirects_so_refresh_cannot_resubmit(self):
        self.client.force_login(self.alice)
        response = self.client.post(reverse("lost_create"), self.payload())
        self.assertEqual(response.status_code, 302)

    # ---- invalid input ----------------------------------------------
    def test_invalid_input_is_rejected_and_nothing_is_saved(self):
        self.client.force_login(self.alice)
        bad_inputs = {
            "item_name": "ab",
            "description": "too short",
            "item_date": (self.today + timedelta(days=1)).isoformat(),
            "category": 99999,
            "location": "",
        }
        for field, value in bad_inputs.items():
            response = self.client.post(
                reverse("lost_create"), self.payload(**{field: value}))
            self.assertEqual(response.status_code, 200, field)
            self.assertTrue(response.context["form"].errors.get(field), field)
        self.assertEqual(ItemReport.objects.count(), 0)

    def test_whitespace_only_name_is_rejected(self):
        self.client.force_login(self.alice)
        self.client.post(reverse("lost_create"), self.payload(item_name="    "))
        self.assertEqual(ItemReport.objects.count(), 0)

    def test_duplicate_submission_is_rejected(self):
        self.client.force_login(self.alice)
        self.client.post(reverse("lost_create"), self.payload())
        response = self.client.post(reverse("lost_create"), self.payload())
        self.assertEqual(ItemReport.objects.count(), 1)
        self.assertContains(response, "already have an open report")

    # ---- login required ---------------------------------------------
    def test_every_lost_page_requires_login(self):
        report = self.make_report()
        urls = [reverse("lost_list"), reverse("lost_create"),
                reverse("lost_detail", args=[report.pk]),
                reverse("lost_update", args=[report.pk]),
                reverse("lost_delete", args=[report.pk])]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse("login"), response["Location"])
        self.client.post(reverse("lost_delete", args=[report.pk]))
        self.assertTrue(ItemReport.objects.filter(pk=report.pk).exists())

    # ---- role checks in the view -------------------------------------
    def test_admin_cannot_create_a_lost_report(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("lost_create")).status_code, 403)
        response = self.client.post(reverse("lost_create"), self.payload())
        self.assertEqual(response.status_code, 403)
        self.assertEqual(ItemReport.objects.count(), 0)

    def test_staff_can_create_a_lost_report(self):
        self.client.force_login(self.staff)
        self.client.post(reverse("lost_create"), self.payload())
        self.assertEqual(ItemReport.objects.filter(user=self.staff).count(), 1)

    def test_admin_can_edit_and_delete_any_report(self):
        report = self.make_report()
        self.client.force_login(self.admin)
        self.client.post(reverse("lost_update", args=[report.pk]),
                         self.payload(item_name="Edited by admin"))
        report.refresh_from_db()
        self.assertEqual(report.item_name, "Edited by admin")
        self.assertEqual(report.user, self.alice)             # owner unchanged
        self.client.post(reverse("lost_delete", args=[report.pk]))
        self.assertFalse(ItemReport.objects.filter(pk=report.pk).exists())

    # ---- blocked access to another user's record --------------------
    def test_user_cannot_view_edit_or_delete_another_users_report(self):
        report = self.make_report(user=self.alice)
        self.client.force_login(self.bob)
        for name in ("lost_detail", "lost_update", "lost_delete"):
            self.assertEqual(
                self.client.get(reverse(name, args=[report.pk])).status_code,
                404, name)
        self.client.post(reverse("lost_update", args=[report.pk]),
                         self.payload(item_name="Hacked"))
        self.client.post(reverse("lost_delete", args=[report.pk]))
        report.refresh_from_db()
        self.assertEqual(report.item_name, "Blue bottle")

    def test_list_shows_only_own_reports(self):
        self.make_report(user=self.alice, item_name="Alice's umbrella")
        self.make_report(user=self.bob, item_name="Bob's keys")
        self.client.force_login(self.alice)
        response = self.client.get(reverse("lost_list"))
        self.assertContains(response, "Alice&#x27;s umbrella")
        self.assertNotContains(response, "Bob&#x27;s keys")

    # ---- POST only, confirmation, CSRF -------------------------------
    def test_delete_needs_post_and_a_get_only_shows_confirmation(self):
        report = self.make_report()
        self.client.force_login(self.alice)
        response = self.client.get(reverse("lost_delete", args=[report.pk]))
        self.assertContains(response, "Delete this report?")
        self.assertTrue(ItemReport.objects.filter(pk=report.pk).exists())
        response = self.client.post(
            reverse("lost_delete", args=[report.pk]), follow=True)
        self.assertFalse(ItemReport.objects.filter(pk=report.pk).exists())
        self.assertContains(response, "Lost report deleted")

    def test_forms_reject_post_without_csrf_token(self):
        report = self.make_report()
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.alice)
        for url, data in [(reverse("lost_create"), self.payload()),
                          (reverse("lost_update", args=[report.pk]), self.payload()),
                          (reverse("lost_delete", args=[report.pk]), {})]:
            self.assertEqual(client.post(url, data).status_code, 403, url)
        self.assertEqual(ItemReport.objects.count(), 1)

    # ---- business rules ----------------------------------------------
    def test_returned_report_cannot_be_edited(self):
        report = self.make_report(status=ItemReport.Status.RETURNED)
        self.client.force_login(self.alice)
        self.client.post(reverse("lost_update", args=[report.pk]),
                         self.payload(item_name="Changed"))
        report.refresh_from_db()
        self.assertEqual(report.item_name, "Blue bottle")

    def test_model_validators_reject_bad_data_outside_the_form(self):
        from django.core.exceptions import ValidationError
        report = ItemReport(
            user=self.alice, category=self.category, location=self.location,
            item_name="ab", description="short",
            item_date=self.today + timedelta(days=3))
        with self.assertRaises(ValidationError) as ctx:
            report.full_clean()
        self.assertEqual(
            set(ctx.exception.error_dict), {"item_name", "description", "item_date"})


class ErrorPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user("alice")

    @override_settings(DEBUG=False)
    def test_unknown_url_and_unknown_id_show_custom_404(self):
        self.client.force_login(self.user)
        for url in ("/no/such/page/", reverse("lost_detail", args=[999999]),
                    reverse("found_detail", args=[999999]),
                    reverse("claim_detail", args=[999999]),
                    reverse("item_detail", args=[999999])):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 404, url)
            self.assertTemplateUsed(response, "404.html")

    @override_settings(DEBUG=False)
    def test_server_error_shows_custom_500_without_traceback(self):
        client = Client(raise_request_exception=False)
        client.force_login(self.user)
        with mock.patch("items.views.LostReportListView.get_queryset",
                        side_effect=RuntimeError("secret internal detail")):
            response = client.get(reverse("lost_list"))
        self.assertEqual(response.status_code, 500)
        self.assertContains(response, "Something went wrong", status_code=500)
        self.assertNotContains(response, "secret internal detail", status_code=500)
        self.assertNotContains(response, "Traceback", status_code=500)

    @override_settings(DEBUG=False)
    def test_csrf_failure_uses_friendly_page(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse("lost_create"), {})
        self.assertEqual(response.status_code, 403)
        self.assertTemplateUsed(response, "403_csrf.html")