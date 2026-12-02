"""PD3: access control for claims."""
from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from items.models import Category, ItemReport, Location, VerificationQuestion
from .models import Claim

Role = CustomUser.Role


def make_user(username, role=Role.STUDENT):
    return CustomUser.objects.create_user(
        username=username, email=f"{username}@cit.edu",
        password="Str0ng!Pass-2026", role=role)


class ClaimAccessHardeningTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user("boss", Role.ADMIN)
        cls.staff = make_user("staffer", Role.STAFF)
        cls.alice = make_user("alice")
        cls.bob = make_user("bob")
        category, location = Category.objects.first(), Location.objects.first()
        cls.item = ItemReport.objects.create(
            user=cls.staff, category=category, location=location,
            report_type=ItemReport.ReportType.FOUND, item_name="Red scarf",
            item_date="2026-11-01", description="Red wool scarf, slightly worn.")
        cls.question = VerificationQuestion.objects.create(
            item_report=cls.item, question_text="What colour?",
            correct_answer="Red")
        cls.claim = Claim.objects.create(item_report=cls.item, claimant=cls.alice)

    def test_claim_pages_require_login(self):
        for name in ("claim_detail", "claim_update", "claim_withdraw", "claim_review"):
            response = self.client.get(reverse(name, args=[self.claim.pk]))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn(reverse("login"), response["Location"])

    def test_other_user_cannot_view_edit_or_withdraw_a_claim(self):
        self.client.force_login(self.bob)
        for name in ("claim_detail", "claim_update", "claim_withdraw"):
            self.assertEqual(
                self.client.get(reverse(name, args=[self.claim.pk])).status_code,
                404, name)
        self.client.post(reverse("claim_withdraw", args=[self.claim.pk]))
        self.assertTrue(Claim.objects.filter(pk=self.claim.pk).exists())

    def test_staff_can_only_see_their_own_claims(self):
        self.client.force_login(self.staff)
        self.assertEqual(
            self.client.get(reverse("claim_detail", args=[self.claim.pk])).status_code,
            404)
        self.assertNotContains(self.client.get(reverse("claim_list")), "Red scarf")

    def test_admin_can_see_every_claim(self):
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.get(reverse("claim_detail", args=[self.claim.pk])).status_code,
            200)

    def test_withdraw_requires_post_and_confirmation_page(self):
        self.client.force_login(self.alice)
        response = self.client.get(reverse("claim_withdraw", args=[self.claim.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Claim.objects.filter(pk=self.claim.pk).exists())
        self.client.post(reverse("claim_withdraw", args=[self.claim.pk]))
        self.assertFalse(Claim.objects.filter(pk=self.claim.pk).exists())

    def test_item_with_claims_cannot_be_deleted_even_at_database_level(self):
        from django.db.models import ProtectedError
        with self.assertRaises(ProtectedError):
            self.item.delete()

    def test_review_page_works_for_a_decided_claim_with_no_reviewer(self):
        """A rejected claim whose reviewer is empty (NULL) must not crash."""
        Claim.objects.filter(pk=self.claim.pk).update(
            status=Claim.Status.REJECTED, reviewed_by=None)
        self.client.force_login(self.admin)
        response = self.client.get(reverse("claim_review", args=[self.claim.pk]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reviewed by")
        self.assertContains(response, "System")