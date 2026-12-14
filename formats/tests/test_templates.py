"""Rendered format pages: content, French vocabulary, permissions, builder wiring, calibration report."""
import io
import json
import re

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase

from formats.models import CanFormat

ROLES = ("admin", "methods", "planner", "purchasing", "manager", "viewer")


class FormatFixtures(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ROLES:
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()
        cls.released = CanFormat.objects.filter(status="released").first()

    def client_for(self, role):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c

    def get(self, role, path):
        return self.client_for(role).get(path)

    def draft(self, role="methods"):
        """A draft version of a released format (new version button)."""
        c = self.client_for(role)
        r = c.post(f"/formats/{self.released.pk}/new-version/", follow=True)
        return CanFormat.objects.get(code=self.released.code, version=2), r


class FormatPages(FormatFixtures):
    # -- list ----------------------------------------------------------------------------------
    def test_list_renders_for_every_role_with_actions_by_role(self):
        for role in ROLES:
            r = self.get(role, "/formats/")
            self.assertEqual(r.status_code, 200, role)
            self.assertContains(r, "Formats de boîte")
            self.assertContains(r, self.released.code)
        self.assertContains(self.get("methods", "/formats/"), "Nouveau format")
        self.assertNotContains(self.get("viewer", "/formats/"), "Nouveau format")

    def test_list_filters_by_status(self):
        r = self.get("viewer", "/formats/?status=draft")
        self.assertContains(r, "Aucun format")

    # -- detail --------------------------------------------------------------------------------
    def test_detail_shows_parameters_stepper_loss_bar_and_history(self):
        r = self.get("viewer", f"/formats/{self.released.pk}/")
        for text in ("Paramètres", "Gamme de fabrication", "Découpe", "Vernissage", "Impression", "Pliage des fonds et sertissage",
                     "flans par feuille (géométrique)", "Historique des versions", "Consommables par boîte", "Étalonnage"):
            self.assertContains(r, text)
        self.assertEqual(r.content.decode().count('class="step"'), 7)
        self.assertContains(r, "seg-net")
        self.assertNotContains(r, "Nouvelle version")
        self.assertNotContains(r, "Valider le format")

    def test_detail_loss_bar_widths_use_a_dot_decimal(self):
        html = self.get("viewer", f"/formats/{self.released.pk}/").content.decode()
        widths = re.findall(r'inline-size:([^;"]+)%', html)
        self.assertEqual(len(widths), 3)
        for w in widths:
            self.assertRegex(w, r"^\d+(\.\d+)?$")

    def test_detail_actions_follow_status_and_role(self):
        r = self.get("methods", f"/formats/{self.released.pk}/")
        self.assertContains(r, "Nouvelle version")
        self.assertContains(r, "Archiver")
        draft, _ = self.draft()
        r = self.get("methods", f"/formats/{draft.pk}/")
        for text in ("Modifier", "Consommables", "Valeurs imprimées", "Confirmer le rendement", "Valider le format"):
            self.assertContains(r, text)
        self.assertContains(r, "Brouillon")
        self.assertContains(r, f"/formats/{self.released.pk}/")          # version history links back
        self.assertNotContains(self.get("planner", f"/formats/{draft.pk}/"), "Valider le format")

    def test_detail_shows_printed_vs_computed_with_delta_cells(self):
        r = self.get("viewer", f"/formats/{self.released.pk}/")
        self.assertRegex(r.content.decode(), r"delta-(ok|minor|alert)")
        self.assertContains(r, "Imprimé")

    def test_estimated_consumables_carry_the_badge(self):
        draft, _ = self.draft()
        draft.consumables.all().delete()           # a new version copies measured rates, which estimation never overwrites
        self.client_for("methods").post(f"/formats/{draft.pk}/consumables/estimate/")
        draft.refresh_from_db()
        r = self.get("viewer", f"/formats/{draft.pk}/")
        self.assertContains(r, "± 10 %")
        self.assertContains(r, "badge-estimate")

    # -- builder -------------------------------------------------------------------------------
    def test_builder_is_wired_to_the_geometry_api(self):
        r = self.get("methods", "/formats/new/")
        self.assertContains(r, 'data-api="/api/formats/geometry/"')
        self.assertContains(r, "js/format_builder.js")
        self.assertContains(r, "Aperçu de l'imbrication")
        for text in ("Diamètre (mm)", "Hauteur (mm)", "Flans par feuille (étalonné)", "Enregistrer le brouillon"):
            self.assertContains(r, text)
        for field_id in ("id_sheet", "id_diameter_mm", "id_height_mm", "id_seam_overlap_mm", "id_web_mm",
                         "id_calibrated_flans_per_sheet"):     # ids read by the builder script
            self.assertContains(r, f'id="{field_id}"')

    def test_builder_api_returns_what_the_script_draws(self):
        c = self.client_for("methods")
        f = self.released
        r = c.post("/api/formats/geometry/", data=json.dumps({
            "sheet": f.sheet_id, "diameter_mm": str(f.diameter_mm), "height_mm": str(f.height_mm),
            "seam_overlap_mm": str(f.seam_overlap_mm), "web_mm": str(f.web_mm)}), content_type="application/json")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        for key in ("flan_width_mm", "flan_height_mm", "n_geo", "flag", "cols", "rows", "sheet", "loss", "pieces"):
            self.assertIn(key, data)
        self.assertEqual(len(data["pieces"]), data["n_geo"])
        self.assertTrue({"x", "y", "w", "h"} <= set(data["pieces"][0]))

    def test_builder_forbidden_without_catalog_capability(self):
        self.assertEqual(self.get("planner", "/formats/new/").status_code, 403)
        self.assertEqual(self.get("viewer", "/formats/new/").status_code, 403)

    def test_released_format_cannot_be_edited(self):
        r = self.client_for("methods").get(f"/formats/{self.released.pk}/edit/", follow=True)
        self.assertContains(r, "Seul un format brouillon peut être modifié")

    def test_draft_edit_form_prefills_values(self):
        draft, _ = self.draft()
        r = self.get("methods", f"/formats/{draft.pk}/edit/")
        self.assertContains(r, f'value="{draft.code}"')
        self.assertContains(r, "v2")

    # -- consumables, routing, confirmations ---------------------------------------------------
    def test_consumables_form_has_toggle_formset_and_template_row(self):
        draft, _ = self.draft()
        r = self.get("methods", f"/formats/{draft.pk}/consumables/")
        for text in ("Manuel", "Estimé", "Proposer les taux estimés", "Ajouter une ligne", "consumables-TOTAL_FORMS",
                     'id="consumable-empty"', "__prefix__", f"/formats/{draft.pk}/consumables/estimate/"):
            self.assertContains(r, text)
        self.assertEqual(self.get("viewer", f"/formats/{draft.pk}/consumables/").status_code, 403)

    def test_consumables_formset_saves_a_row(self):
        draft, _ = self.draft()
        draft.consumables.all().delete()
        c = self.client_for("methods")
        page = c.get(f"/formats/{draft.pk}/consumables/")
        formset = page.context["formset"]
        material = formset.forms[-1].fields["material"].queryset.first()
        data = {f"consumables-{k}": v for k, v in {"TOTAL_FORMS": 1, "INITIAL_FORMS": 0, "MIN_NUM_FORMS": 0,
                                                    "MAX_NUM_FORMS": 1000}.items()}
        data.update({"consumables-0-material": material.pk, "consumables-0-rate_per_can": "0.5",
                     "consumables-0-source": "measured"})
        r = c.post(f"/formats/{draft.pk}/consumables/", data, follow=True)
        self.assertContains(r, "Taux de consommables enregistrés.")
        self.assertEqual(draft.consumables.count(), 1)

    def test_routing_form_lists_the_seven_fixed_phases(self):
        r = self.get("methods", f"/formats/{self.released.pk}/routing/")
        for text in ("Gamme", "Découpe", "Vernissage", "Impression", "Roulage et soudage", "Poudrage", "Profil de cadence par défaut"):
            self.assertContains(r, text)
        self.assertEqual(r.context["formset"].total_form_count(), 7)
        self.assertEqual(self.get("viewer", f"/formats/{self.released.pk}/routing/").status_code, 403)

    def test_confirmation_calibration_and_yield_forms_render_in_french(self):
        draft, _ = self.draft()
        checks = {
            "confirmation": ("Confirmation fournisseur", "Machine", "Date de confirmation", "Enregistrer"),
            "calibration": ("Valeurs imprimées", "Quantité de référence", "Tolérance (±)"),
            "confirm-yield": ("Confirmer le rendement géométrique", "Confirmer"),
        }
        for slug, texts in checks.items():
            r = self.get("methods", f"/formats/{draft.pk}/{slug}/")
            self.assertEqual(r.status_code, 200, slug)
            for text in texts:
                self.assertContains(r, text)
        self.assertEqual(self.get("planner", f"/formats/{draft.pk}/calibration/").status_code, 403)

    def test_yield_confirmation_post_is_shown_on_the_detail(self):
        draft, _ = self.draft()
        r = self.client_for("methods").post(f"/formats/{draft.pk}/confirm-yield/", {"text": "Vérifié sur plan"}, follow=True)
        self.assertContains(r, "Rendement géométrique confirmé")
        self.assertContains(r, "Vérifié sur plan")

    # -- report --------------------------------------------------------------------------------
    def test_calibration_report_has_kpi_flags_and_delta_cells(self):
        for role in ROLES:
            self.assertEqual(self.get(role, "/formats/calibration-report/").status_code, 200, role)
        r = self.get("viewer", "/formats/calibration-report/")
        for text in ("Taux de réussite", "N géométrique", "N étalonné", "Écart", "Tolérance"):
            self.assertContains(r, text)
        self.assertRegex(r.content.decode(), r"delta-(ok|minor|alert)")
        self.assertContains(r, "badge-conforme")


class FormatThickness(FormatFixtures):
    """The sheet thickness is visible in the format form, list and detail (it comes from the sheet)."""

    def test_form_shows_a_read_only_thickness_and_feeds_it_from_the_sheet_options(self):
        html = self.get("methods", "/formats/new/").content.decode()
        self.assertIn("Épaisseur (mm)", html)
        self.assertRegex(html, r'<input[^>]*name="sheet_thickness"[^>]*readonly')
        self.assertRegex(html, r'<option value="\d+"[^>]*data-thickness="0\.16"')
        self.assertIn("ép. 0,16 mm", html)
        self.assertIn('data-manage-url="/sheets/"', html)
        self.assertIn('data-manage-url="/ends/"', html)

    def test_edit_form_prefills_the_thickness(self):
        draft = CanFormat.objects.filter(status="draft").first()
        if draft is None:
            self.skipTest("no draft format in the seed")
        html = self.get("methods", f"/formats/{draft.pk}/edit/").content.decode()
        self.assertIn(f'value="{draft.sheet.thickness_mm.normalize():f}"', html)

    def test_thickness_is_not_an_editable_field_of_the_format(self):
        self.assertNotIn("sheet_thickness", [f.name for f in CanFormat._meta.get_fields()])

    def test_list_and_detail_show_the_thickness(self):
        lst = self.get("viewer", "/formats/")
        self.assertContains(lst, "Épaisseur (mm)")
        detail = self.get("viewer", f"/formats/{self.released.pk}/")
        self.assertContains(detail, "Épaisseur")
        self.assertContains(detail, f"{self.released.sheet.thickness_mm.normalize():f}".replace(".", ","))


class CalibrationLines(FormatFixtures):
    """Printed values are line items (BOM code, value, tolerance), not two JSON boxes."""

    def post(self, lines, role="admin"):
        body = {"reference_quantity": 1000000, "lines-TOTAL_FORMS": len(lines), "lines-INITIAL_FORMS": 0,
                "lines-MIN_NUM_FORMS": 0, "lines-MAX_NUM_FORMS": 1000}
        for i, (code, expected, tol) in enumerate(lines):
            body.update({f"lines-{i}-code": code, f"lines-{i}-expected": expected, f"lines-{i}-tolerance": tol})
        draft = CanFormat.objects.filter(status="draft").first() or self.released
        return draft, self.client_for(role).post(f"/formats/{draft.pk}/calibration/", body)

    def test_form_shows_lines_not_json(self):
        html = self.get("admin", f"/formats/{self.released.pk}/calibration/").content.decode()
        self.assertNotIn('name="expected"', html)
        self.assertIn("lines-TOTAL_FORMS", html)
        self.assertIn("cal-empty-row", html)
        self.assertIn("SHEETS — Feuilles de fer blanc", html)

    def test_post_builds_expected_and_tolerance(self):
        fmt, r = self.post([("SHEETS", "41667", ""), ("PALLET", "290", "1")])
        self.assertEqual(r.status_code, 302, r.content[:200])
        rec = CanFormat.objects.get(pk=fmt.pk).calibration
        self.assertEqual(rec.expected, {"SHEETS": 41667, "PALLET": 290})
        self.assertEqual(rec.tolerance, {"PALLET": 1})

    def test_errors(self):
        _, r = self.post([("SHEETS", "1", ""), ("SHEETS", "2", "")])
        self.assertContains(r, "deux fois")
        _, r = self.post([("N2", "", "")])
        self.assertContains(r, "obligatoire")
