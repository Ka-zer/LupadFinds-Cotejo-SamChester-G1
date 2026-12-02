from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import CustomUser
from items.models import Category, ItemReport, Location

Role = CustomUser.Role
PW = "Str0ng!Pass-2026"


def make_user(role, name=None):
    name = name or role.lower()
    return CustomUser.objects.create_user(
        username=name, email=f"{name}@cit.edu", password=PW, role=role)


class ManagePagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user(Role.ADMIN)
        cls.student = make_user(Role.STUDENT)
        cls.staff = make_user(Role.STAFF)
        cls.cat = Category.objects.get(name="Bags")   # seeded by migration
        cls.loc = Location.objects.get(name="Library")  # seeded by migration

    def urls(self):
        return [reverse("manage_users"),
                reverse("manage_user_edit", args=[self.student.pk]),
                reverse("manage_catalog"),
                reverse("manage_catalog_add", args=["category"]),
                reverse("manage_catalog_edit", args=["category", self.cat.pk]),
                reverse("manage_catalog_delete", args=["category", self.cat.pk])]

    def test_all_manage_pages_require_login(self):
        for url in self.urls():
            response = self.client.get(url)
            self.assertEqual(response.status_code, 302, url)
            self.assertIn(reverse("login"), response["Location"])

    def test_student_and_staff_get_403_on_every_manage_page(self):
        for user in (self.student, self.staff):
            self.client.force_login(user)
            for url in self.urls():
                self.assertEqual(self.client.get(url).status_code, 403, url)
        # and cannot change anything by POSTing directly
        self.client.force_login(self.student)
        self.client.post(reverse("manage_user_edit", args=[self.student.pk]),
                         {"role": Role.ADMIN, "is_active": "on"})
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, Role.STUDENT)

    def test_admin_can_open_every_manage_page(self):
        self.client.force_login(self.admin)
        for url in self.urls():
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_admin_can_change_a_users_role_and_status(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("manage_user_edit", args=[self.student.pk]),
            {"role": Role.STAFF}, follow=True)          # is_active left off
        self.assertRedirects(response, reverse("manage_users"))
        self.assertContains(response, "User updated successfully.")
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, Role.STAFF)
        self.assertFalse(self.student.is_active)

    def test_admin_cannot_demote_or_deactivate_themselves(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("manage_user_edit", args=[self.admin.pk]),
            {"role": Role.STUDENT})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "cannot remove your own admin role")
        self.assertContains(response, "cannot deactivate your own account")
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, Role.ADMIN)
        self.assertTrue(self.admin.is_active)

    def test_invalid_role_is_rejected(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("manage_user_edit", args=[self.student.pk]),
            {"role": "SUPERBOSS", "is_active": "on"})
        self.assertEqual(response.status_code, 200)
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, Role.STUDENT)

    def test_unknown_user_or_catalog_ids_give_404(self):
        self.client.force_login(self.admin)
        for url in (reverse("manage_user_edit", args=[99999]),
                    reverse("manage_catalog_edit", args=["category", 99999]),
                    reverse("manage_catalog_delete", args=["location", 99999]),
                    "/manage/catalog/banana/new/"):
            self.assertEqual(self.client.get(url).status_code, 404, url)

class DjangoAdminShortcutTests(TestCase):
    def test_django_admin_link_only_for_staff_admins(self):
        plain = make_user(Role.ADMIN, "plainadmin")            # is_staff False
        boss = make_user(Role.ADMIN, "bossadmin")
        boss.is_staff = True
        boss.save()
        for user, expected in ((plain, False), (boss, True)):
            self.client.force_login(user)
            for name in ("manage_users", "manage_catalog"):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                if expected:
                    self.assertContains(response, 'href="/admin/')
                else:
                    self.assertNotContains(response, 'href="/admin/')


class UserDeleteTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user(Role.ADMIN)
        cls.student = make_user(Role.STUDENT)
        cls.staff = make_user(Role.STAFF)

    def delete_url(self, user):
        return reverse("manage_user_delete", args=[user.pk])

    def test_get_only_shows_confirmation_and_post_deletes(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(self.delete_url(self.staff)),
                            "Delete this user?")
        self.assertTrue(CustomUser.objects.filter(pk=self.staff.pk).exists())
        r = self.client.post(self.delete_url(self.staff), follow=True)
        self.assertContains(r, "deleted.")
        self.assertFalse(CustomUser.objects.filter(pk=self.staff.pk).exists())

    def test_non_admins_and_anonymous_cannot_delete(self):
        self.assertEqual(self.client.post(self.delete_url(self.staff)).status_code, 302)
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(self.delete_url(self.staff)).status_code, 403)
        self.assertTrue(CustomUser.objects.filter(pk=self.staff.pk).exists())

    def test_admin_cannot_delete_themselves(self):
        self.client.force_login(self.admin)
        r = self.client.post(self.delete_url(self.admin), follow=True)
        self.assertContains(r, "cannot delete your own account")
        self.assertTrue(CustomUser.objects.filter(pk=self.admin.pk).exists())

    def test_superuser_cannot_be_deleted(self):
        boss = CustomUser.objects.create_superuser(
            username="boss", email="boss@cit.edu", password=PW)
        self.client.force_login(self.admin)
        r = self.client.post(self.delete_url(boss), follow=True)
        self.assertContains(r, "superuser cannot be deleted")
        self.assertTrue(CustomUser.objects.filter(pk=boss.pk).exists())

    def test_user_with_reports_is_protected(self):
        ItemReport.objects.create(
            user=self.student, category=Category.objects.get(name="Bags"),
            location=Location.objects.get(name="Library"), report_type="LOST",
            item_name="Umbrella", description="A blue umbrella with a handle.",
            item_date="2026-11-05")
        self.client.force_login(self.admin)
        r = self.client.post(self.delete_url(self.student), follow=True)
        self.assertContains(r, "still has item reports")
        self.assertTrue(CustomUser.objects.filter(pk=self.student.pk).exists())

    def test_unknown_user_gives_404_and_csrf_is_required(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(
            reverse("manage_user_delete", args=[99999])).status_code, 404)
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.admin)
        self.assertEqual(strict.post(self.delete_url(self.staff)).status_code, 403)
        self.assertTrue(CustomUser.objects.filter(pk=self.staff.pk).exists())


class CatalogRulesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = make_user(Role.ADMIN)
        cls.student = make_user(Role.STUDENT)
        cls.cat = Category.objects.get(name="Bags")   # seeded by migration
        cls.loc = Location.objects.get(name="Library")  # seeded by migration

    def setUp(self):
        self.client.force_login(self.admin)

    def test_add_category_and_location(self):
        r = self.client.post(reverse("manage_catalog_add", args=["category"]),
                             {"name": "  Rain   Gear "}, follow=True)
        self.assertContains(r, "Category added.")
        self.assertTrue(Category.objects.filter(name="Rain Gear").exists())
        r = self.client.post(reverse("manage_catalog_add", args=["location"]),
                             {"name": "Gym"}, follow=True)
        self.assertContains(r, "Location added.")

    def test_duplicate_name_is_rejected_ignoring_case(self):
        r = self.client.post(reverse("manage_catalog_add", args=["category"]),
                             {"name": "bags"})
        self.assertContains(r, "That name already exists.")
        self.assertEqual(Category.objects.filter(name__iexact="bags").count(), 1)

    def test_too_short_or_blank_name_is_rejected(self):
        before = Location.objects.count()
        for bad in ("", " ", "a"):
            self.client.post(reverse("manage_catalog_add", args=["location"]),
                             {"name": bad})
        self.assertEqual(Location.objects.count(), before)

    def test_edit_keeps_own_name_but_blocks_anothers(self):
        url = reverse("manage_catalog_edit", args=["category", self.cat.pk])
        self.assertEqual(self.client.post(url, {"name": "Bags"}).status_code, 302)
        r = self.client.post(url, {"name": "phones"})
        self.assertContains(r, "That name already exists.")

    def test_delete_needs_post_and_get_only_confirms(self):
        url = reverse("manage_catalog_delete", args=["location", self.loc.pk])
        self.assertContains(self.client.get(url), "Delete this location?")
        self.assertTrue(Location.objects.filter(pk=self.loc.pk).exists())
        r = self.client.post(url, follow=True)
        self.assertContains(r, "Location deleted.")
        self.assertFalse(Location.objects.filter(pk=self.loc.pk).exists())

    def test_category_in_use_cannot_be_deleted(self):
        ItemReport.objects.create(
            user=self.student, category=self.cat, location=self.loc,
            report_type="LOST", item_name="Umbrella",
            description="A blue umbrella with a wooden handle.",
            item_date="2026-11-05")
        url = reverse("manage_catalog_delete", args=["category", self.cat.pk])
        r = self.client.post(url, follow=True)
        self.assertContains(r, "used by existing reports")
        self.assertTrue(Category.objects.filter(pk=self.cat.pk).exists())

    def test_catalog_and_user_forms_reject_post_without_csrf(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.admin)
        for url, data in (
                (reverse("manage_catalog_add", args=["category"]), {"name": "Umbrellas"}),
                (reverse("manage_catalog_delete", args=["category", self.cat.pk]), {}),
                (reverse("manage_user_edit", args=[self.student.pk]),
                 {"role": Role.ADMIN, "is_active": "on"})):
            self.assertEqual(strict.post(url, data).status_code, 403, url)
        self.assertFalse(Category.objects.filter(name="Umbrellas").exists())
        self.assertTrue(Category.objects.filter(pk=self.cat.pk).exists())
        self.student.refresh_from_db()
        self.assertEqual(self.student.role, Role.STUDENT)

    def test_sidebar_links_no_longer_point_to_django_admin(self):
        r = self.client.get(reverse("admin_dashboard"))
        self.assertContains(r, reverse("manage_users"))
        self.assertContains(r, reverse("manage_catalog"))
        self.assertNotContains(r, 'href="/admin/')