from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from items.models import Category, ItemReport, Location, VerificationQuestion
from .models import Claim


class ClaimVerificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = CustomUser.objects.create_user(
            username="admin1", password="TestPass!23", email="admin1@cit.edu",
            role=CustomUser.Role.ADMIN)
        cls.staff = CustomUser.objects.create_user(
            username="staff", password="TestPass!23", email="staff@cit.edu",
            role=CustomUser.Role.STAFF)
        cls.student = CustomUser.objects.create_user(
            username="student", password="TestPass!23", email="student@cit.edu",
            role=CustomUser.Role.STUDENT)
        cls.other = CustomUser.objects.create_user(
            username="other", password="TestPass!23", email="other@cit.edu",
            role=CustomUser.Role.STUDENT)

        cls.category, _ = Category.objects.get_or_create(name="Umbrellas")
        cls.location, _ = Location.objects.get_or_create(name="Library")
        cls.item = ItemReport.objects.create(
            user=cls.staff, category=cls.category, location=cls.location,
            report_type=ItemReport.ReportType.FOUND,
            item_name="Blue umbrella", item_date="2026-11-01",
            description="Blue umbrella with a broken handle.")
        cls.q1 = VerificationQuestion.objects.create(
            item_report=cls.item, position=1,
            question_text="What colour is it?", correct_answer="Blue")
        cls.q2 = VerificationQuestion.objects.create(
            item_report=cls.item, position=2,
            question_text="Where was it found?", correct_answer="Library")

    def login(self, user):
        self.client.force_login(user)

    def submit_claim(self, user, colour="Blue", place="Library"):
        self.login(user)
        return self.client.post(
            reverse("claim_create", args=[self.item.pk]),
            {f"question_{self.q1.pk}": colour,
             f"question_{self.q2.pk}": place},
            follow=True)

    def submit_other_claim(self):
        """A second claimant with wrong answers, so it stays pending."""
        self.submit_claim(self.other, colour="Green", place="Canteen")
        return Claim.objects.get(item_report=self.item, claimant=self.other)

    # ---- Claim verification (claimant side) ----

    def test_correct_answers_are_auto_verified(self):
        self.submit_claim(self.student)
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.assertEqual(claim.status, Claim.Status.VERIFIED)
        self.assertTrue(claim.all_answers_correct)

    def test_wrong_answers_stay_pending(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.assertEqual(claim.status, Claim.Status.PENDING)
        self.assertFalse(claim.all_answers_correct)

    def test_editing_pending_answers_can_verify(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.client.post(
            reverse("claim_update", args=[claim.pk]),
            {f"question_{self.q1.pk}": "Blue",
             f"question_{self.q2.pk}": "Library"})
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.VERIFIED)

    def test_cannot_claim_own_report(self):
        self.submit_claim(self.staff)
        self.assertFalse(Claim.objects.filter(
            item_report=self.item, claimant=self.staff).exists())

    def test_cannot_claim_a_lost_report(self):
        lost = ItemReport.objects.create(
            user=self.staff, category=self.category, location=self.location,
            report_type=ItemReport.ReportType.LOST,
            item_name="Lost wallet", item_date="2026-11-01",
            description="Black wallet with an ID inside.")
        VerificationQuestion.objects.create(
            item_report=lost, question_text="Colour?", correct_answer="Black")
        self.login(self.student)
        self.client.post(reverse("claim_create", args=[lost.pk]), {"question_1": "Black"})
        self.assertFalse(Claim.objects.filter(item_report=lost).exists())

    def test_duplicate_claim_is_blocked(self):
        self.submit_claim(self.student)
        self.submit_claim(self.student)
        self.assertEqual(Claim.objects.filter(
            item_report=self.item, claimant=self.student).count(), 1)

    def test_only_pending_claims_can_be_withdrawn(self):
        self.submit_claim(self.student)  # auto-verified
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.client.post(reverse("claim_withdraw", args=[claim.pk]))
        self.assertTrue(Claim.objects.filter(pk=claim.pk).exists())

        Claim.objects.filter(pk=claim.pk).update(status=Claim.Status.PENDING)
        self.client.post(reverse("claim_withdraw", args=[claim.pk]))
        self.assertFalse(Claim.objects.filter(pk=claim.pk).exists())

    def test_item_detail_offers_claim_button(self):
        self.login(self.student)
        response = self.client.get(reverse("item_detail", args=[self.item.pk]))
        self.assertContains(response, "Claim this item")
        self.assertContains(response, reverse("claim_create", args=[self.item.pk]))

    # ---- Admin claim review (F-07) ----

    def test_student_cannot_review_claims(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        url = reverse("claim_review", args=[claim.pk])
        self.assertEqual(self.client.get(url).status_code, 403)
        response = self.client.post(url, {"decision": "approve"})
        self.assertEqual(response.status_code, 403)
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.PENDING)

    def test_staff_cannot_review_claims(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.login(self.staff)
        self.assertEqual(self.client.get(reverse("claim_review_queue")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("claim_review", args=[claim.pk])).status_code, 403)

    def test_admin_approve_then_complete_marks_item_returned(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        other = self.submit_other_claim()
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.login(self.admin)
        url = reverse("claim_review", args=[claim.pk])

        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {"decision": "approve", "remarks": "ID checked"})
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.VERIFIED)
        self.assertEqual(claim.reviewed_by, self.admin)
        self.assertIsNotNone(claim.reviewed_at)
        self.assertEqual(claim.remarks, "ID checked")

        self.client.post(url, {"decision": "complete", "remarks": "Collected"})
        claim.refresh_from_db()
        self.item.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.COMPLETED)
        self.assertEqual(self.item.status, ItemReport.Status.RETURNED)
        self.assertEqual(other.status, Claim.Status.REJECTED)
        self.assertTrue(other.remarks)

    def test_reject_requires_remarks(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.login(self.admin)
        url = reverse("claim_review", args=[claim.pk])

        response = self.client.post(url, {"decision": "reject", "remarks": ""})
        self.assertEqual(response.status_code, 400)
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.PENDING)

        self.client.post(url, {"decision": "reject", "remarks": "Answers do not match."})
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.REJECTED)
        self.assertEqual(claim.reviewed_by, self.admin)

    def test_decided_claim_cannot_be_decided_again(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.login(self.admin)
        url = reverse("claim_review", args=[claim.pk])
        self.client.post(url, {"decision": "reject", "remarks": "Not the owner."})
        self.client.post(url, {"decision": "approve"})
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.REJECTED)

    def test_review_queue_lists_open_claims_and_claimant_sees_remarks(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.login(self.admin)
        self.assertContains(self.client.get(reverse("claim_review_queue")), "Blue umbrella")
        self.client.post(reverse("claim_review", args=[claim.pk]),
                         {"decision": "reject", "remarks": "Colour is wrong."})
        self.login(self.student)
        self.assertContains(
            self.client.get(reverse("claim_detail", args=[claim.pk])), "Colour is wrong.")