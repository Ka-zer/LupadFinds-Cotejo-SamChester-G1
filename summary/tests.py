import csv
import io

from django.test import TestCase
from django.urls import reverse

from accounts.models import CustomUser
from items.models import Category, ItemReport, Location


class SummaryReportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        make = CustomUser.objects.create_user
        cls.admin = make(username="admin1", password="TestPass!23",
                         email="admin1@cit.edu", role=CustomUser.Role.ADMIN)
        cls.staff = make(username="staff", password="TestPass!23",
                         email="staff@cit.edu", role=CustomUser.Role.STAFF)
        cls.student = make(username="student", password="TestPass!23",
                           email="student@cit.edu", role=CustomUser.Role.STUDENT)

        ItemReport.objects.all().delete()
        cls.umbrellas = Category.objects.get_or_create(name="Umbrellas")[0]
        cls.bags = Category.objects.get_or_create(name="Bags")[0]
        cls.library = Location.objects.get_or_create(name="Library")[0]
        cls.canteen = Location.objects.get_or_create(name="Canteen")[0]

        cls.make_report("LOST", cls.umbrellas, cls.library, "2026-10-05")
        cls.make_report("LOST", cls.umbrellas, cls.canteen, "2026-10-20")
        cls.make_report("FOUND", cls.umbrellas, cls.library, "2026-11-02")
        cls.make_report("FOUND", cls.bags, cls.library, "2026-11-03",
                        status="RETURNED")
        cls.make_report("LOST", cls.bags, cls.canteen, "2026-11-10",
                        status="RETURNED")

    @classmethod
    def make_report(cls, kind, category, location, day, status="OPEN"):
        return ItemReport.objects.create(
            user=cls.student, category=category, location=location,
            report_type=kind, item_name=f"{kind} item {day}",
            item_date=day, description="A description long enough.",
            status=status)

    def login(self, user):
        self.client.force_login(user)

    def rows(self, response, key):
        return {row["label"]: row for row in response.context["report"][key]}

    # ---- access ----

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(reverse("summary_report"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("login", response.url)

    def test_students_and_staff_get_403(self):
        for user in (self.student, self.staff):
            self.login(user)
            self.assertEqual(
                self.client.get(reverse("summary_report")).status_code, 403)
            self.assertEqual(self.client.get(
                reverse("summary_export", args=["category"])).status_code, 403)

    def test_admin_can_open_the_report(self):
        self.login(self.admin)
        self.assertEqual(
            self.client.get(reverse("summary_report")).status_code, 200)

    # ---- numbers ----

    def test_totals_count_lost_found_and_returned(self):
        self.login(self.admin)
        totals = self.client.get(reverse("summary_report")).context["report"]["totals"]
        self.assertEqual(totals["lost"], 3)
        self.assertEqual(totals["found"], 2)
        self.assertEqual(totals["returned"], 2)
        self.assertEqual(totals["total"], 5)

    def test_counts_by_category(self):
        self.login(self.admin)
        rows = self.rows(self.client.get(reverse("summary_report")), "by_category")
        self.assertEqual((rows["Umbrellas"]["lost"], rows["Umbrellas"]["found"],
                          rows["Umbrellas"]["returned"]), (2, 1, 0))
        self.assertEqual((rows["Bags"]["lost"], rows["Bags"]["found"],
                          rows["Bags"]["returned"]), (1, 1, 2))

    def test_counts_by_place(self):
        self.login(self.admin)
        rows = self.rows(self.client.get(reverse("summary_report")), "by_location")
        self.assertEqual(rows["Library"]["total"], 3)
        self.assertEqual(rows["Canteen"]["total"], 2)

    def test_counts_by_month_and_by_day(self):
        self.login(self.admin)
        response = self.client.get(reverse("summary_report"))
        months = [(r["label"].month, r["total"]) for r in response.context["report"]["by_date"]]
        self.assertEqual(months, [(10, 2), (11, 3)])

        response = self.client.get(reverse("summary_report") + "?group=day")
        self.assertEqual(len(response.context["report"]["by_date"]), 5)

    # ---- filters ----

    def test_date_range_filter(self):
        self.login(self.admin)
        response = self.client.get(
            reverse("summary_report") + "?date_from=2026-11-01&date_to=2026-11-30")
        self.assertEqual(response.context["report"]["totals"]["total"], 3)

    def test_category_and_place_filters(self):
        self.login(self.admin)
        response = self.client.get(
            reverse("summary_report")
            + f"?category={self.umbrellas.pk}&location={self.library.pk}")
        totals = response.context["report"]["totals"]
        self.assertEqual((totals["lost"], totals["found"]), (1, 1))

    def test_end_date_before_start_date_is_an_error(self):
        self.login(self.admin)
        response = self.client.get(
            reverse("summary_report") + "?date_from=2026-11-30&date_to=2026-11-01")
        self.assertIsNone(response.context["report"])
        self.assertContains(response, "cannot be before the start date")

    def test_no_matches_shows_empty_message(self):
        self.login(self.admin)
        response = self.client.get(
            reverse("summary_report") + "?date_from=2030-01-01")
        self.assertEqual(response.context["report"]["totals"]["total"], 0)
        self.assertContains(response, "No reports match these filters.")

    # ---- CSV export ----

    def parse(self, response):
        return list(csv.reader(io.StringIO(response.content.decode())))

    def test_csv_export_by_category(self):
        self.login(self.admin)
        response = self.client.get(reverse("summary_export", args=["category"]))
        self.assertEqual(response["Content-Type"], "text/csv")
        self.assertIn("attachment", response["Content-Disposition"])
        rows = self.parse(response)
        self.assertEqual(rows[0], ["Category", "Lost", "Found", "Returned", "Total"])
        self.assertIn(["Umbrellas", "2", "1", "0", "3"], rows)
        self.assertEqual(rows[-1], ["Total", "3", "2", "2", "5"])

    def test_csv_export_respects_filters(self):
        self.login(self.admin)
        response = self.client.get(
            reverse("summary_export", args=["date"]) + "?date_from=2026-11-01")
        rows = self.parse(response)
        self.assertEqual(rows[0][0], "Month")
        self.assertEqual(rows[-1], ["Total", "1", "2", "2", "3"])

    def test_csv_export_unknown_table_is_404(self):
        self.login(self.admin)
        self.assertEqual(self.client.get(
            reverse("summary_export", args=["nonsense"])).status_code, 404)

    def test_csv_export_with_bad_filters_redirects_back(self):
        self.login(self.admin)
        response = self.client.get(
            reverse("summary_export", args=["location"])
            + "?date_from=2026-11-30&date_to=2026-11-01")
        self.assertRedirects(response, reverse("summary_report"))

    def test_csv_cells_cannot_become_formulas(self):
        evil = Category.objects.create(name="=SUM(A1)")
        self.make_report("LOST", evil, self.library, "2026-11-11")
        self.login(self.admin)
        content = self.client.get(
            reverse("summary_export", args=["category"])).content.decode()
        self.assertIn("'=SUM(A1)", content)

    # ---- navigation ----

    def test_admin_dashboard_and_sidebar_link_to_reports(self):
        self.login(self.admin)
        response = self.client.get(reverse("admin_dashboard"))
        self.assertContains(response, reverse("summary_report"))
        self.assertEqual(response.context["total_returned"], 2)