from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from claims.models import Claim
from items.models import Category, ItemReport, Location, VerificationQuestion
from .models import Notification


class NotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make = CustomUser.objects.create_user
        cls.admin = make(username="admin1", password="TestPass!23",
                         email="admin1@cit.edu", role=CustomUser.Role.ADMIN)
        cls.finder = make(username="finder", password="TestPass!23",
                          email="finder@cit.edu", role=CustomUser.Role.STAFF)
        cls.student = make(username="student", password="TestPass!23",
                           email="student@cit.edu", role=CustomUser.Role.STUDENT)
        cls.other = make(username="other", password="TestPass!23",
                         email="other@cit.edu", role=CustomUser.Role.STUDENT)

        category, _ = Category.objects.get_or_create(name="Umbrellas")
        location, _ = Location.objects.get_or_create(name="Library")
        cls.item = ItemReport.objects.create(
            user=cls.finder, category=category, location=location,
            report_type=ItemReport.ReportType.FOUND,
            item_name="Blue umbrella", item_date="2026-11-01",
            description="Blue umbrella with a broken handle.")
        cls.q1 = VerificationQuestion.objects.create(
            item_report=cls.item, position=1,
            question_text="What colour is it?", correct_answer="Blue")

    def login(self, user):
        self.client.force_login(user)

    def claim(self, user, colour="Blue"):
        self.login(user)
        self.client.post(reverse("claim_create", args=[self.item.pk]),
                         {f"question_{self.q1.pk}": colour})
        return Claim.objects.get(item_report=self.item, claimant=user)

    def kinds(self, user):
        return list(Notification.objects.filter(user=user)
                    .order_by("id").values_list("kind", flat=True))

    def make(self, user, **kwargs):
        data = {"kind": Notification.Kind.NEW_CLAIM, "title": "Title",
                "message": "Message", "link": "/claims/"}
        data.update(kwargs)
        return Notification.objects.create(user=user, **data)

    # ---- creation (triggers) ----

    def test_pending_claim_notifies_finder_and_admin(self):
        self.claim(self.student, colour="Green")
        self.assertEqual(self.kinds(self.finder), ["NEW_CLAIM"])
        self.assertEqual(self.kinds(self.admin), ["REVIEW_NEEDED"])
        self.assertEqual(self.kinds(self.student), [])

    def test_auto_verified_claim_notifies_finder_but_not_admin(self):
        self.claim(self.student, colour="Blue")
        self.assertEqual(self.kinds(self.finder), ["NEW_CLAIM"])
        self.assertEqual(self.kinds(self.admin), [])

    def test_finder_link_goes_to_their_report_not_the_claim(self):
        self.claim(self.student, colour="Green")
        note = Notification.objects.get(user=self.finder)
        self.assertEqual(note.link, self.item.get_absolute_url())

    def test_approve_reject_complete_notify_claimant(self):
        claim = self.claim(self.student, colour="Green")
        self.login(self.admin)
        url = reverse("claim_review", args=[claim.pk])
        self.client.post(url, {"decision": "approve", "remarks": "ID checked"})
        self.client.post(url, {"decision": "complete"})
        self.assertEqual(self.kinds(self.student),
                         ["CLAIM_APPROVED", "CLAIM_COMPLETED"])
        self.assertIn("ID checked", Notification.objects.get(
            user=self.student, kind="CLAIM_APPROVED").message)

    def test_rejection_message_contains_the_reason(self):
        claim = self.claim(self.student, colour="Green")
        self.login(self.admin)
        self.client.post(reverse("claim_review", args=[claim.pk]),
                         {"decision": "reject", "remarks": "Colour is wrong."})
        note = Notification.objects.get(user=self.student, kind="CLAIM_REJECTED")
        self.assertIn("Colour is wrong.", note.message)

    def test_completion_notifies_finder_and_closes_other_claims(self):
        claim = self.claim(self.student, colour="Green")
        self.claim(self.other, colour="Green")
        self.login(self.admin)
        url = reverse("claim_review", args=[claim.pk])
        self.client.post(url, {"decision": "approve"})
        self.client.post(url, {"decision": "complete"})
        self.assertIn("ITEM_RETURNED", self.kinds(self.finder))
        self.assertEqual(self.kinds(self.other)[-1], "CLAIM_REJECTED")

    def test_withdrawn_claim_removes_its_notifications(self):
        claim = self.claim(self.student, colour="Green")
        self.assertTrue(Notification.objects.filter(claim=claim).exists())
        self.login(self.student)
        self.client.post(reverse("claim_withdraw", args=[claim.pk]))
        self.assertFalse(Notification.objects.filter(claim_id=claim.pk).exists())

    # ---- read / update / delete ----

    def test_login_required(self):
        response = self.client.get(reverse("notification_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_list_shows_only_own_notifications(self):
        self.make(self.student, title="Mine")
        self.make(self.other, title="Not mine")
        self.login(self.student)
        response = self.client.get(reverse("notification_list"))
        self.assertContains(response, "Mine")
        self.assertNotContains(response, "Not mine")

    def test_unread_filter(self):
        self.make(self.student, title="Unread one")
        self.make(self.student, title="Read one", is_read=True)
        self.login(self.student)
        response = self.client.get(reverse("notification_list") + "?filter=unread")
        self.assertContains(response, "Unread one")
        self.assertNotContains(response, "Read one")

    def test_open_marks_read_and_redirects_to_link(self):
        note = self.make(self.student, link="/claims/")
        self.login(self.student)
        response = self.client.get(reverse("notification_open", args=[note.pk]))
        self.assertRedirects(response, "/claims/", fetch_redirect_response=False)
        note.refresh_from_db()
        self.assertTrue(note.is_read)

    def test_cannot_open_toggle_or_delete_someone_elses(self):
        note = self.make(self.other)
        self.login(self.student)
        self.assertEqual(self.client.get(
            reverse("notification_open", args=[note.pk])).status_code, 404)
        self.assertEqual(self.client.post(
            reverse("notification_toggle", args=[note.pk])).status_code, 404)
        self.assertEqual(self.client.post(
            reverse("notification_delete", args=[note.pk])).status_code, 404)
        self.assertTrue(Notification.objects.filter(pk=note.pk).exists())

    def test_toggle_read_and_unread(self):
        note = self.make(self.student)
        self.login(self.student)
        self.client.post(reverse("notification_toggle", args=[note.pk]))
        note.refresh_from_db()
        self.assertTrue(note.is_read)
        self.client.post(reverse("notification_toggle", args=[note.pk]))
        note.refresh_from_db()
        self.assertFalse(note.is_read)

    def test_delete_own_notification(self):
        note = self.make(self.student)
        self.login(self.student)
        self.client.post(reverse("notification_delete", args=[note.pk]))
        self.assertFalse(Notification.objects.filter(pk=note.pk).exists())

    def test_mark_all_read_only_affects_own(self):
        mine = self.make(self.student)
        theirs = self.make(self.other)
        self.login(self.student)
        self.client.post(reverse("notification_mark_all_read"))
        mine.refresh_from_db()
        theirs.refresh_from_db()
        self.assertTrue(mine.is_read)
        self.assertFalse(theirs.is_read)

    def test_clear_read_keeps_unread(self):
        read = self.make(self.student, is_read=True)
        unread = self.make(self.student)
        self.login(self.student)
        self.client.post(reverse("notification_clear_read"))
        self.assertFalse(Notification.objects.filter(pk=read.pk).exists())
        self.assertTrue(Notification.objects.filter(pk=unread.pk).exists())

    def test_get_is_not_allowed_for_changing_actions(self):
        note = self.make(self.student)
        self.login(self.student)
        for name, args in (("notification_toggle", [note.pk]),
                           ("notification_delete", [note.pk]),
                           ("notification_mark_all_read", []),
                           ("notification_clear_read", [])):
            self.assertEqual(
                self.client.get(reverse(name, args=args)).status_code, 405)

    def test_external_next_url_is_ignored(self):
        note = self.make(self.student)
        self.login(self.student)
        response = self.client.post(
            reverse("notification_toggle", args=[note.pk]),
            {"next": "https://evil.example.com/"})
        self.assertRedirects(response, reverse("notification_list"))

    # ---- badge and dashboards ----

    def test_sidebar_badge_counts_unread(self):
        self.make(self.student)
        self.make(self.student)
        self.make(self.student, is_read=True)
        self.login(self.student)
        response = self.client.get(reverse("notification_list"))
        self.assertEqual(response.context["unread_notification_count"], 2)

    def test_every_role_dashboard_shows_recent_notifications(self):
        for user, name in ((self.student, "student_dashboard"),
                           (self.finder, "staff_dashboard"),
                           (self.admin, "admin_dashboard")):
            self.make(user, title=f"Hello {user.username}")
            self.login(user)
            response = self.client.get(reverse(name))
            self.assertContains(response, "Recent notifications")
            self.assertContains(response, f"Hello {user.username}")