from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from items.models import Category, ItemReport, Location, VerificationQuestion
from .models import Claim


class ClaimVerificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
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

    def test_student_cannot_decide_claims(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        response = self.client.post(reverse("claim_reject", args=[claim.pk]))
        self.assertEqual(response.status_code, 403)
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.PENDING)

    def test_staff_verify_and_complete_marks_item_returned(self):
        self.submit_claim(self.student, colour="Green", place="Canteen")
        claim = Claim.objects.get(item_report=self.item, claimant=self.student)
        self.login(self.staff)

        self.client.post(reverse("claim_verify", args=[claim.pk]))
        claim.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.VERIFIED)

        self.client.post(reverse("claim_complete", args=[claim.pk]))
        claim.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(claim.status, Claim.Status.COMPLETED)
        self.assertEqual(self.item.status, ItemReport.Status.RETURNED)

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
