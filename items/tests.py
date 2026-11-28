from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from claims.models import Claim
from .forms import QuestionFormSet
from .models import Category, ItemReport, Location, VerificationQuestion

PREFIX = QuestionFormSet.get_default_prefix()


def make_user(username, role=CustomUser.Role.STUDENT):
    return CustomUser.objects.create_user(
        username=username, email=f"{username}@cit.edu", password="pass12345!", role=role)


def found_post(questions, **overrides):
    """Build POST data for the found form + its question formset."""
    category = Category.objects.first()
    location = Location.objects.first()
    data = {
        "item_name": "Black umbrella",
        "category": category.pk,
        "location": location.pk,
        "item_date": timezone.localdate().isoformat(),
        "description": "Large black umbrella with a wooden handle.",
        f"{PREFIX}-TOTAL_FORMS": len(questions),
        f"{PREFIX}-INITIAL_FORMS": 0,
        f"{PREFIX}-MIN_NUM_FORMS": 1,
        f"{PREFIX}-MAX_NUM_FORMS": 5,
    }
    for i, (q, a) in enumerate(questions):
        data[f"{PREFIX}-{i}-question_text"] = q
        data[f"{PREFIX}-{i}-correct_answer"] = a
    data.update(overrides)
    return data


class FoundItemTests(TestCase):
    def setUp(self):
        self.student = make_user("student1")
        self.other = make_user("student2")
        self.staff = make_user("staff1", CustomUser.Role.STAFF)
        self.admin = make_user("admin1", CustomUser.Role.ADMIN)
        self.url_new = reverse("found_create")

    def create_report(self, user=None, n_questions=2):
        report = ItemReport.objects.create(
            user=user or self.student, category=Category.objects.first(),
            location=Location.objects.first(), report_type="FOUND",
            item_name="Blue wallet", description="A blue leather wallet.",
            item_date=timezone.localdate())
        for i in range(n_questions):
            VerificationQuestion.objects.create(
                item_report=report, question_text=f"Question number {i}?",
                correct_answer=f"answer {i}", position=i + 1)
        return report

    # ---- access ----
    def test_login_required(self):
        for name in ("found_list", "found_create"):
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302)
            self.assertIn("/accounts/login/", r.url)

    def test_students_and_staff_can_open_form_admin_gets_403(self):
        for user, code in ((self.student, 200), (self.staff, 200), (self.admin, 403)):
            self.client.force_login(user)
            self.assertEqual(self.client.get(self.url_new).status_code, code, user)

    # ---- create ----
    def test_create_saves_report_and_questions(self):
        self.client.force_login(self.student)
        r = self.client.post(self.url_new, found_post(
            [("What sticker is on it?", "Blue star"), ("What is inside?", "Keys")]), follow=True)
        self.assertEqual(r.status_code, 200)
        report = ItemReport.objects.get(item_name="Black umbrella")
        self.assertEqual(report.report_type, "FOUND")
        self.assertEqual(report.user, self.student)
        self.assertEqual(report.status, "OPEN")
        qs = list(report.verification_questions.all())
        self.assertEqual([q.position for q in qs], [1, 2])
        self.assertEqual(qs[0].correct_answer, "Blue star")
        self.assertContains(r, "Found item reported successfully.")

    def test_create_requires_a_question(self):
        self.client.force_login(self.student)
        r = self.client.post(self.url_new, found_post([("", "")]))
        self.assertEqual(r.status_code, 200)
        self.assertFalse(ItemReport.objects.exists())
        self.assertContains(r, "Please fix the errors below.")

    def test_question_and_answer_validation(self):
        self.client.force_login(self.student)
        r = self.client.post(self.url_new, found_post([("Hi?", "x")]))
        self.assertContains(r, "at least 5 characters")
        self.assertContains(r, "at least 2 characters")
        self.assertFalse(ItemReport.objects.exists())

    def test_future_date_rejected(self):
        self.client.force_login(self.student)
        future = (timezone.localdate() + timedelta(days=3)).isoformat()
        r = self.client.post(self.url_new, found_post(
            [("What sticker is on it?", "Blue star")], item_date=future))
        self.assertContains(r, "The date found cannot be in the future.")
        self.assertFalse(ItemReport.objects.exists())

    def test_optional_blank_extra_question_is_ignored(self):
        self.client.force_login(self.student)
        self.client.post(self.url_new, found_post(
            [("What sticker is on it?", "Blue star"), ("", "")]))
        self.assertEqual(VerificationQuestion.objects.count(), 1)

    # ---- read / ownership ----
    def test_only_owner_and_admin_see_report_and_answers(self):
        report = self.create_report()
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("found_detail", args=[report.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("found_update", args=[report.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("found_delete", args=[report.pk])).status_code, 404)
        self.client.force_login(self.student)
        r = self.client.get(reverse("found_detail", args=[report.pk]))
        self.assertContains(r, "answer 0")
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("found_detail", args=[report.pk])), "answer 0")

    def test_lists_are_scoped_by_role(self):
        mine = self.create_report(self.student)
        theirs = self.create_report(self.other)
        self.client.force_login(self.student)
        r = self.client.get(reverse("found_list"))
        self.assertEqual(list(r.context["reports"]), [mine])
        self.client.force_login(self.admin)
        self.assertEqual(len(self.client.get(reverse("found_list")).context["reports"]), 2)

    def test_found_and_lost_lists_do_not_mix(self):
        found = self.create_report()
        lost = ItemReport.objects.create(
            user=self.student, category=Category.objects.first(), location=Location.objects.first(),
            report_type="LOST", item_name="Lost keys", description="Keys on a red ring.",
            item_date=timezone.localdate())
        self.client.force_login(self.student)
        self.assertNotContains(self.client.get(reverse("found_list")), "Lost keys")
        self.assertNotContains(self.client.get(reverse("lost_list")), "Blue wallet")
        self.assertEqual(self.client.get(reverse("found_detail", args=[lost.pk])).status_code, 404)

    # ---- update ----
    def edit_data(self, report, **overrides):
        qs = list(report.verification_questions.all())
        data = {
            "item_name": "Blue wallet (updated)",
            "category": report.category_id, "location": report.location_id,
            "item_date": report.item_date.isoformat(),
            "description": "A blue leather wallet with a zipper.",
            f"{PREFIX}-TOTAL_FORMS": len(qs) + 1,
            f"{PREFIX}-INITIAL_FORMS": len(qs),
            f"{PREFIX}-MIN_NUM_FORMS": 1, f"{PREFIX}-MAX_NUM_FORMS": 5,
        }
        for i, q in enumerate(qs):
            data[f"{PREFIX}-{i}-id"] = q.pk
            data[f"{PREFIX}-{i}-item_report"] = report.pk
            data[f"{PREFIX}-{i}-question_text"] = q.question_text
            data[f"{PREFIX}-{i}-correct_answer"] = q.correct_answer
        data[f"{PREFIX}-{len(qs)}-question_text"] = ""
        data[f"{PREFIX}-{len(qs)}-correct_answer"] = ""
        data.update(overrides)
        return data

    def test_edit_changes_adds_and_deletes_questions(self):
        report = self.create_report(n_questions=2)
        q1, q2 = report.verification_questions.all()
        self.client.force_login(self.student)
        n = 2
        data = self.edit_data(report, **{
            f"{PREFIX}-0-correct_answer": "changed answer",
            f"{PREFIX}-1-DELETE": "on",
            f"{PREFIX}-{n}-question_text": "A brand new question?",
            f"{PREFIX}-{n}-correct_answer": "new answer",
        })
        r = self.client.post(reverse("found_update", args=[report.pk]), data, follow=True)
        self.assertContains(r, "Found report updated successfully.")
        report.refresh_from_db()
        self.assertEqual(report.item_name, "Blue wallet (updated)")
        qs = list(report.verification_questions.all())
        self.assertEqual(len(qs), 2)
        self.assertEqual(qs[0].correct_answer, "changed answer")
        self.assertEqual(qs[1].question_text, "A brand new question?")
        self.assertGreater(qs[1].position, qs[0].position)
        self.assertFalse(VerificationQuestion.objects.filter(pk=q2.pk).exists())

    def test_edit_cannot_remove_every_question(self):
        report = self.create_report(n_questions=1)
        self.client.force_login(self.student)
        data = self.edit_data(report, **{f"{PREFIX}-0-DELETE": "on"})
        r = self.client.post(reverse("found_update", args=[report.pk]), data)
        self.assertContains(r, "needs at least one verification question")
        self.assertEqual(report.verification_questions.count(), 1)

    def test_admin_can_edit_any_report(self):
        report = self.create_report(self.student, n_questions=1)
        self.client.force_login(self.admin)
        r = self.client.post(reverse("found_update", args=[report.pk]), self.edit_data(report), follow=True)
        self.assertContains(r, "Found report updated successfully.")
        report.refresh_from_db()
        self.assertEqual(report.user, self.student)          # owner unchanged

    # ---- delete / claims rules ----
    def test_delete_without_claims(self):
        report = self.create_report()
        self.client.force_login(self.student)
        url = reverse("found_delete", args=[report.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, follow=True)
        self.assertContains(r, "Found report deleted.")
        self.assertFalse(ItemReport.objects.filter(pk=report.pk).exists())
        self.assertEqual(VerificationQuestion.objects.count(), 0)

    def test_report_with_claims_cannot_be_deleted_and_questions_lock(self):
        report = self.create_report()
        Claim.objects.create(item_report=report, claimant=self.other)
        self.client.force_login(self.student)
        r = self.client.post(reverse("found_delete", args=[report.pk]), follow=True)
        self.assertContains(r, "already has claims")
        self.assertTrue(ItemReport.objects.filter(pk=report.pk).exists())
        self.assertEqual(self.client.get(reverse("found_delete", args=[report.pk])).status_code, 302)
        # editing still allowed for item details, but questions stay as they are
        edit_url = reverse("found_update", args=[report.pk])
        page = self.client.get(edit_url)
        self.assertContains(page, "can no longer be changed")
        data = self.edit_data(report)
        data["item_name"] = "Renamed wallet"
        self.client.post(edit_url, data)
        report.refresh_from_db()
        self.assertEqual(report.item_name, "Renamed wallet")
        self.assertEqual(report.verification_questions.count(), 2)

    # ---- integration with search + claims ----
    def test_ui_created_item_can_be_claimed_by_someone_else(self):
        self.client.force_login(self.student)
        self.client.post(self.url_new, found_post([("What sticker is on it?", "Blue star")]))
        report = ItemReport.objects.get()
        self.client.force_login(self.other)
        detail = self.client.get(reverse("item_detail", args=[report.pk]))
        self.assertContains(detail, "Claim this item")
        self.assertNotContains(detail, "Blue star")                 # answers stay private
        self.assertEqual(self.client.get(reverse("claim_create", args=[report.pk])).status_code, 200)
        r = self.client.post(reverse("claim_create", args=[report.pk]),
                             {f"question_{report.verification_questions.first().pk}": "blue star"})
        self.assertEqual(Claim.objects.get().status, Claim.Status.VERIFIED)

    def test_owner_sees_manage_buttons_on_search_detail(self):
        report = self.create_report()
        self.client.force_login(self.student)
        r = self.client.get(reverse("item_detail", args=[report.pk]))
        self.assertContains(r, reverse("found_update", args=[report.pk]))
        self.client.force_login(self.other)
        r = self.client.get(reverse("item_detail", args=[report.pk]))
        self.assertNotContains(r, reverse("found_update", args=[report.pk]))

    def test_search_finds_found_reports(self):
        self.create_report()
        self.client.force_login(self.other)
        r = self.client.get(reverse("item_search"), {"report_type": "FOUND", "q": "wallet"})
        self.assertContains(r, "Blue wallet")

    # ---- dashboards + sidebar ----
    def test_dashboards_and_sidebar(self):
        self.create_report()
        for user, name in ((self.student, "student_dashboard"), (self.staff, "staff_dashboard"),
                           (self.admin, "admin_dashboard")):
            self.client.force_login(user)
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, name)
            self.assertContains(r, reverse("found_list"))
        self.client.force_login(self.student)
        r = self.client.get(reverse("student_dashboard"))
        self.assertEqual(r.context["my_found_count"], 1)
        self.assertContains(r, "Blue wallet")
        self.client.force_login(self.admin)
        r = self.client.get(reverse("admin_dashboard"))
        self.assertEqual(r.context["total_found"], 1)