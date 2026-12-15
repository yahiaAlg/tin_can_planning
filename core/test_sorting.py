import re

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts import views as account_views
from catalog import views as catalog_views
from core import views as core_views
from formats import views as format_views
from planning import views as planning_views

PAGES = [  # url name, sort keys of the page
    ("catalog:sheet_list", catalog_views.SHEET_SORT), ("catalog:end_list", catalog_views.END_SORT),
    ("catalog:rate_list", catalog_views.RATE_SORT), ("catalog:psf_list", catalog_views.PSF_SORT),
    ("accounts:user_list", account_views.USER_SORT), ("core:audit", core_views.AUDIT_SORT),
    ("formats:list", format_views.FORMAT_SORT), ("planning:order_list", planning_views.ORDER_SORT),
    ("planning:approval_list", planning_views.APPROVAL_SORT), ("planning:printspec_list", planning_views.PRINTSPEC_SORT),
]


class ColumnFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)
        cls.admin = User.objects.create_superuser("root", "root@example.com", "pw-12345-xyz")
        cls.admin.profile.role = "admin"
        cls.admin.profile.save()

    def setUp(self):
        self.client.force_login(self.admin)

    def test_every_column_accepts_a_text_filter(self):
        for name, columns in PAGES:
            for key in columns:
                for text in ("a", "1", "26/10/2025", "10,5", "oui", "actif", "'; drop"):
                    with self.subTest(page=name, key=key, text=text):
                        self.assertEqual(self.client.get(reverse(name), {"f_" + key: text}).status_code, 200)

    def test_filter_row_and_form_are_drawn(self):
        html = self.client.get(reverse("catalog:sheet_list")).content.decode()
        self.assertIn('<form id="colfilter"', html)
        self.assertIn('name="f_thickness_mm"', html)
        self.assertIn('form="colfilter"', html)

    def test_text_matches_what_the_user_reads(self):
        def codes(name, **params):
            return re.findall(r'<td class="mono">([^<]+)</td>', self.client.get(reverse(name), params).content.decode())
        everything = codes("catalog:sheet_list")
        self.assertTrue(everything)
        tin = codes("catalog:sheet_list", f_nature="fer blanc")           # French label of a coded value
        self.assertTrue(tin and set(tin) < set(everything) | set(tin))
        self.assertEqual(codes("catalog:sheet_list", f_nature="zzz"), [])
        self.assertEqual(codes("catalog:sheet_list", f_code="01"), ["01"])  # contains, case-insensitive text
        self.assertLessEqual(len(codes("catalog:sheet_list", f_is_active="inactif")), len(everything))
        self.assertEqual(sorted(codes("catalog:sheet_list", f_is_active="actif") +
                                codes("catalog:sheet_list", f_is_active="inactif")), sorted(everything))

    def test_dates_are_typed_the_french_way(self):
        html = self.client.get(reverse("catalog:rate_list"), {"f_effective_from": "26/10/2025"}).content.decode()
        self.assertIn("COAT_INT_WHITE", html)
        html = self.client.get(reverse("catalog:rate_list"), {"f_effective_from": "27/10/2025"}).content.decode()
        self.assertNotIn("COAT_INT_WHITE", html)

    def test_filters_combine_with_sort_and_survive_header_links(self):
        html = self.client.get(reverse("formats:list"), {"f_code": "OF", "sort": "version"}).content.decode()
        link = re.search(r'<a href="([^"]*)">Version', html).group(1)
        self.assertIn("f_code=OF", link)
        self.assertIn("sort=-version", link)
        self.assertIn('class="colfilter-active"', html)
        self.assertIn('value="OF"', html)

    def test_price_filter_is_refused_without_the_permission(self):
        viewer = User.objects.create_user("viewer", password="pw-12345-xyz")
        viewer.profile.role = "viewer"
        viewer.profile.save()
        self.client.force_login(viewer)
        everything = self.client.get(reverse("catalog:rate_list")).content.decode()
        filtered = self.client.get(reverse("catalog:rate_list"), {"f_unit_price": "1"}).content.decode()
        self.assertEqual(everything.count("<tr"), filtered.count("<tr"))


class ColumnSortingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)
        cls.admin = User.objects.create_superuser("root", "root@example.com", "pw-12345-xyz")
        cls.admin.profile.role = "admin"
        cls.admin.profile.save()

    def setUp(self):
        self.client.force_login(self.admin)

    def test_every_sortable_column_works_both_ways(self):
        for name, columns in PAGES:
            for key in columns:
                for sort in (key, "-" + key):
                    with self.subTest(page=name, sort=sort):
                        self.assertEqual(self.client.get(reverse(name), {"sort": sort}).status_code, 200)

    def test_unknown_key_is_ignored(self):
        self.assertEqual(self.client.get(reverse("catalog:sheet_list"), {"sort": "-nope; drop"}).status_code, 200)

    def test_sheets_ascending_and_descending(self):
        def codes(sort):
            html = self.client.get(reverse("catalog:sheet_list"), {"sort": sort}).content.decode()
            return re.findall(r'<td class="mono">(\d\d)</td>', html)
        asc, desc = codes("thickness_mm"), codes("-thickness_mm")
        self.assertTrue(asc and sorted(asc) != [] and len(asc) == len(desc))
        self.assertNotEqual(asc, desc)

    def test_header_links_toggle_and_keep_filters(self):
        html = self.client.get(reverse("formats:list"), {"q": "OF", "sort": "version", "page": "1"}).content.decode()
        self.assertIn('aria-sort="ascending"', html)
        link = re.search(r'<a href="([^"]*)">Version', html).group(1)
        self.assertIn("sort=-version", link)
        self.assertIn("q=OF", link)
        self.assertNotIn("page=", link)
        html = self.client.get(reverse("formats:list"), {"q": "OF", "sort": "-version"}).content.decode()
        self.assertIn('aria-sort="descending"', html)
        self.assertIn("sort=version", re.search(r'<a href="([^"]*)">Version', html).group(1))

    def test_prices_cannot_be_sorted_without_the_permission(self):
        viewer = User.objects.create_user("viewer", password="pw-12345-xyz")
        viewer.profile.role = "viewer"
        viewer.profile.save()
        self.client.force_login(viewer)
        html = self.client.get(reverse("catalog:rate_list"), {"sort": "unit_price"}).content.decode()
        self.assertNotIn('href="?sort=unit_price', html)
        self.assertNotIn('href="?sort=-unit_price', html)
        self.assertNotIn('aria-sort="ascending"', html)
