"""Rendered catalog pages: content, French vocabulary, permissions and price privacy."""
import io
import json
import re
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase

from catalog.models import MaterialRate


class CatalogPages(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ("admin", "methods", "planner", "purchasing", "viewer"):
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()

    def get(self, role, path):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c.get(path)

    def test_sheet_list_shows_mass_duplicate_warning_and_actions_by_role(self):
        r = self.get("methods", "/sheets/")
        self.assertContains(r, "1,107")                        # 0.16 × 952 × 926 at 7850 kg/m³
        self.assertContains(r, "W-DUP-DIM")
        self.assertContains(r, "Nouvelle feuille")
        self.assertNotContains(self.get("viewer", "/sheets/"), "Nouvelle feuille")

    def test_sheet_form_is_french(self):
        r = self.get("methods", "/sheets/new/")
        for text in ("Épaisseur (mm)", "Largeur (mm)", "Fer blanc EN 10202", "Enregistrer"):
            self.assertContains(r, text)

    def test_end_list_has_comparison_panel_with_drawable_data(self):
        r = self.get("viewer", "/ends/")
        self.assertContains(r, "Comparaison des dispositions")
        self.assertContains(r, "pièces par feuille")
        data = re.search(r'<script id="layout-data" type="application/json">(.*?)</script>', r.content.decode(), re.S)
        geometries = json.loads(data.group(1))
        ends = list(r.context["layout_comparison"])
        first = next(i for i, c in enumerate(ends) if c["reference"] == "Fond NEO Ø99")
        self.assertEqual((ends[first]["n_straight"], ends[first]["n_hex"]), (72, 77))
        self.assertEqual(len(geometries[first]["straight"]), 72)
        self.assertEqual(len(geometries[first]["hex"]), 77)
        self.assertTrue(any(c["diff"] for c in geometries[first]["hex"]))
        self.assertContains(r, "kg par 1 000 pièces")

    def test_rates_never_leak_prices_to_other_roles(self):
        MaterialRate.objects.filter(code="STEEL").update(unit_price=D("12345.67"))
        for role in ("viewer", "planner", "methods"):
            r = self.get(role, "/rates/")
            self.assertNotContains(r, "12\u202f345")
            self.assertContains(r, "bi-lock")
        for role in ("purchasing", "admin"):
            self.assertContains(self.get(role, "/rates/"), "12\u202f345,67\u202fDA")

    def test_missing_price_is_a_dash_not_zero(self):
        r = self.get("purchasing", "/rates/")
        self.assertContains(r, 'title="Prix non saisi"')

    def test_rate_actions_by_role(self):
        self.assertContains(self.get("purchasing", "/rates/"), "Nouveau prix")
        self.assertNotContains(self.get("purchasing", "/rates/"), "Nouveau taux")
        self.assertContains(self.get("methods", "/rates/"), "Nouveau taux")
        self.assertNotContains(self.get("methods", "/rates/"), "Nouveau prix")

    def test_rate_form_price_field_only_for_price_roles(self):
        self.assertNotContains(self.get("methods", "/rates/new/"), "Prix unitaire")
        self.assertContains(self.get("admin", "/rates/new/"), "Prix unitaire")
        steel = MaterialRate.objects.get(code="STEEL")
        self.assertContains(self.get("purchasing", f"/rates/{steel.pk}/price/"), "Nouveau prix pour STEEL")

    def test_psf_list_and_builder(self):
        r = self.get("viewer", "/psf/")
        self.assertContains(r, "D04110311")
        self.assertContains(r, "Découpe")
        r = self.get("methods", "/psf/?family=D&dimension=04")
        self.assertContains(r, "D04110311")
        self.assertNotContains(r, "D01112111")
        b = self.get("methods", "/psf/new/")
        self.assertContains(b, 'id="psf-builder"')
        self.assertContains(b, 'data-url="/api/psf/"')
        self.assertEqual(self.get("viewer", "/psf/new/").status_code, 403)

    def test_machine_cards_show_limits_in_words(self):
        r = self.get("viewer", "/machines/")
        for text in ("Largeur de feuille (mm)", "650 – 1\u202f150", "Profil de cadence", "Soudronic", "Koenig"):
            self.assertContains(r, text)
        self.assertNotContains(r, "Nouvelle machine")
        self.assertContains(self.get("methods", "/machines/"), "Nouvelle machine")

    def test_navigation_marks_the_page_and_all_forms_render(self):
        for path in ("/sheets/new/", "/ends/new/", "/machines/new/"):
            r = self.get("methods", path)
            self.assertEqual(r.status_code, 200, path)
            self.assertContains(r, "csrfmiddlewaretoken")
        self.assertContains(self.get("methods", "/sheets/"), 'data-nav="sheets"')
