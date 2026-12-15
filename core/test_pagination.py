import re

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from catalog.models import SteelSheet
from core.http import PAGE_SIZES


class PaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", verbosity=0)
        cls.admin = User.objects.create_superuser("root", "root@example.com", "pw-12345-xyz")
        cls.admin.profile.role = "admin"
        cls.admin.profile.save()

    def setUp(self):
        self.client.force_login(self.admin)

    def sheets(self, **params):
        html = self.client.get(reverse("catalog:sheet_list"), params).content.decode()
        return html, re.findall(r'<td class="mono">(\d\d)</td>', html)

    def test_sizes_are_offered_and_applied(self):
        total = SteelSheet.objects.count()
        self.assertGreater(total, 10)
        html, codes = self.sheets(per_page=10)
        self.assertEqual(len(codes), 10)
        self.assertIn('name="per_page"', html)
        for n in PAGE_SIZES:
            self.assertIn(f'<option value="{n}"', html)
        self.assertIn('<option value="10" selected>', html)
        _, page2 = self.sheets(per_page=10, page=2)
        self.assertEqual(len(page2), total - 10)
        self.assertFalse(set(codes) & set(page2))

    def test_invalid_size_falls_back_to_the_default(self):
        for bad in ("7", "-5", "abc", "100000", ""):
            _, codes = self.sheets(per_page=bad)
            self.assertEqual(len(codes), min(25, SteelSheet.objects.count()), bad)

    def test_invalid_or_out_of_range_page_never_fails(self):
        for page in ("0", "-1", "999", "abc"):
            self.assertEqual(self.client.get(reverse("catalog:sheet_list"), {"per_page": 10, "page": page}).status_code, 200)

    def test_links_keep_size_sort_and_filters_and_form_keeps_them_too(self):
        html, _ = self.sheets(per_page=10, sort="code", f_is_active="actif")
        link = re.search(r'<a href="([^"]*)">2</a>', html).group(1).replace("&amp;", "&")
        for part in ("per_page=10", "sort=code", "f_is_active=actif", "page=2"):
            self.assertIn(part, link)
        form = re.search(r'<form method="get" class="page-size">(.*?)</form>', html, re.S).group(1)
        self.assertIn('name="sort" value="code"', form)
        self.assertIn('name="f_is_active" value="actif"', form)
        self.assertNotIn('name="page"', form)            # changing the size goes back to page 1

    def test_changing_a_column_filter_or_sort_resets_the_page(self):
        html, _ = self.sheets(per_page=10, page=2)
        link = re.search(r'<a href="([^"]*)">Code', html).group(1)
        self.assertIsNone(re.search(r"(?<![a-z_])page=", link))      # per_page= is not the page
        self.assertIn("per_page=10", link)

    def test_big_lists_get_page_gaps(self):
        html = self.client.get(reverse("core:audit"), {"per_page": 10, "page": 7}).content.decode()
        self.assertIn('class="gap"', html)
        self.assertIn('aria-current="page">7<', html)

    def test_bar_is_hidden_when_everything_fits_the_smallest_size(self):
        html, _ = self.sheets(f_code="01")
        self.assertNotIn('name="per_page"', html)

    def test_every_listing_page_has_the_selector_when_needed(self):
        for name in ("catalog:end_list", "catalog:rate_list", "planning:printspec_list", "planning:approval_list",
                     "catalog:psf_list", "formats:list", "planning:order_list", "accounts:user_list", "core:audit"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name), {"per_page": 10, "page": 2}).status_code, 200)
        self.assertIn('name="per_page"', self.client.get(reverse("catalog:rate_list")).content.decode())

    def test_rate_groups_are_paged_as_a_whole_list(self):
        html = self.client.get(reverse("catalog:rate_list"), {"per_page": 10}).content.decode()
        self.assertEqual(len(re.findall(r'<td class="mono">[A-Z0-9_]+</td><td>', html)), 10)
