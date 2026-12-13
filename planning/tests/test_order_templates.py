"""Order pages rendered for real (no stubbed render): list, form, workspace, roles, price omission, presenters."""
import io
import json
import re
from decimal import Decimal as D
from types import SimpleNamespace

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase

from catalog.models import MachineSpec, MaterialRate
from core.models import SystemSetting
from formats.models import CanFormat, SupplierConfirmation
from planning import presenters, services
from planning.models import ProductionOrder

ROLES = ("admin", "methods", "planner", "purchasing", "manager", "viewer")


class OrderPages(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ROLES:
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()
        cls.fmt = CanFormat.objects.get(code="1/2H OF", status="released")

    def client_for(self, role):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c

    def get(self, role, path):
        return self.client_for(role).get(path)

    def order(self, calculate=True, **kw):
        o = ProductionOrder.objects.create(can_format=kw.pop("fmt", self.fmt), quantity=kw.pop("quantity", 250000),
                                           created_by=User.objects.get(username="planner"), **kw)
        if calculate:
            services.calculate_order(o)
            o.refresh_from_db()
        return o

    # -- list ---------------------------------------------------------------------------------------
    def test_list_for_every_role_and_empty_state(self):
        for role in ROLES:
            r = self.get(role, "/orders/")
            self.assertEqual(r.status_code, 200, role)
            self.assertContains(r, "Ordres de fabrication")
            self.assertContains(r, "Aucun ordre de fabrication")
        self.assertContains(self.get("planner", "/orders/"), "Nouvel ordre")
        self.assertNotContains(self.get("viewer", "/orders/"), "Nouvel ordre")

    def test_list_rows_status_filter_and_scrap_tint(self):
        done = self.order()
        draft = self.order(calculate=False)
        SystemSetting.objects.create(key="approval_threshold_pct", value="1")
        done = self.order(quantity=1000)                                      # recalculated with a threshold set
        r = self.get("viewer", "/orders/")
        for o in (done, draft):
            self.assertContains(r, o.reference)
        self.assertContains(r, "row-warning")
        self.assertContains(r, "Brouillon")
        only = self.get("viewer", "/orders/?status=draft")
        self.assertContains(only, draft.reference)
        self.assertNotContains(only, done.reference)

    # -- form ---------------------------------------------------------------------------------------
    def test_form_has_segmented_toggles_and_preview_wiring(self):
        r = self.get("planner", "/orders/new/")
        self.assertContains(r, 'id="order-form"')
        self.assertContains(r, "/api/calc/preview/")
        self.assertContains(r, "js/order_form.js")
        self.assertContains(r, "Quinconce")
        self.assertContains(r, "Étalonnage")
        self.assertEqual(r.content.decode().count('class="seg-toggle"'), 5)
        self.assertEqual(len(re.findall(r'<input type="radio" name="(?:nesting_layout|rounding_mode)"', r.content.decode())), 4)
        self.assertContains(r, 'value="straight" checked')
        self.assertEqual(self.get("viewer", "/orders/new/").status_code, 403)

    def test_form_post_redirects_to_the_workspace_and_invalid_input_rerenders(self):
        c = self.client_for("planner")
        bad = c.post("/orders/new/", {"can_format": self.fmt.pk, "quantity": "0", "scrap_tolerance_pct": "0",
                                      "nesting_layout": "straight", "rounding_mode": "calibration"})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, "field-error")
        ok = c.post("/orders/new/", {"can_format": self.fmt.pk, "quantity": "1000", "scrap_tolerance_pct": "2",
                                     "nesting_layout": "staggered", "rounding_mode": "purchasing"}, follow=True)
        order = ProductionOrder.objects.get()
        self.assertRedirects(ok, f"/orders/{order.pk}/")
        self.assertContains(ok, order.reference)
        self.assertContains(ok, "Aucun calcul pour l'instant")

    def test_edit_form_keeps_the_selected_modes(self):
        o = self.order(rounding_mode="purchasing", nesting_layout="staggered")
        r = self.get("planner", f"/orders/{o.pk}/edit/")
        html = r.content.decode()
        self.assertRegex(html, r'value="purchasing" checked')
        self.assertRegex(html, r'value="staggered" checked')

    # -- workspace ----------------------------------------------------------------------------------
    def test_workspace_cards_for_a_calculated_order(self):
        o = self.order()
        for role in ROLES:
            r = self.get(role, f"/orders/{o.pk}/")
            self.assertEqual(r.status_code, 200, role)
            for text in ("Paramètres", "Aperçu de l'imbrication", "Contrôle de ligne", "Nomenclature (Mise au Mille)",
                         "Théorique minimum", "Total à acheter", "Versions de taux", o.reference):
                self.assertContains(r, text, msg_prefix=role)
        html = self.get("planner", f"/orders/{o.pk}/").content.decode()
        self.assertEqual(len(re.findall(r'class="step(?: has-warning)?"', html)), 7)
        self.assertIn(f"/api/orders/{o.pk}/nesting/", html)
        self.assertEqual(len(re.findall(r'<template id="trail-\d+">', html)), o.bom_lines.count())
        self.assertEqual(html.count("data-steel-sub"), 3)
        self.assertIn("Σ = 100 %", html)

    def test_steel_sub_lines_info_lines_and_estimate_badge(self):
        o = self.order()
        html = self.get("viewer", f"/orders/{o.pk}/").content.decode()
        self.assertIn("bom-dot net", html)
        self.assertIn("bom-dot seam", html)
        self.assertIn("bom-dot trim", html)
        self.assertIn("bom-info", html)                                       # machine hours: information lines
        self.assertEqual(html.count("badge-estimate"), 0)                     # preset formats carry measured rates
        fmt = CanFormat.objects.get(code="1/2H OF", status="released")
        o.bom_lines.filter(code="N2").update(trail={"rate_per_can": "0.001", "source": "estimated"})
        self.assertIn("badge-estimate", self.get("viewer", f"/orders/{o.pk}/").content.decode())
        self.assertEqual(fmt.pk, self.fmt.pk)

    def test_loss_bar_widths_use_a_dot_decimal(self):
        o = self.order()
        html = self.get("viewer", f"/orders/{o.pk}/").content.decode()
        widths = re.findall(r'inline-size:([^;"]+)%', html)
        self.assertGreaterEqual(len(widths), 9)                               # three bars of three segments
        for w in widths:
            self.assertRegex(w, r"^\d+(\.\d+)?$")

    def test_price_columns_follow_the_role_and_values_are_omitted_not_hidden(self):
        MaterialRate.objects.filter(code="STEEL").update(unit_price=D("123.45"))
        o = self.order()
        expect = {"planner": (False, False), "viewer": (False, False), "methods": (False, False),
                  "manager": (False, True), "purchasing": (True, True), "admin": (True, True)}
        for role, (unit, amount) in expect.items():
            html = self.get(role, f"/orders/{o.pk}/").content.decode()
            self.assertEqual("Prix unitaire" in html, unit, role)
            self.assertEqual(">Montant<" in html, amount, role)
            self.assertEqual("123,45" in html, unit, role)
            self.assertEqual("Coût total" in html, amount, role)
            self.assertEqual("Prix masqués" in html, not unit, role)
            self.assertNotIn("unit_price", html, role)
        # the rate versions table never shows a price
        self.assertNotIn("123", self.get("manager", f"/orders/{o.pk}/").content.decode().split("Versions de taux")[1].split("</table>")[0])

    def test_action_bar_follows_status_and_role(self):
        o = self.order()
        planner = self.get("planner", f"/orders/{o.pk}/")
        for text in ("Calculer", "Modifier", "Émettre", "Annuler l'ordre", "Export CSV", "Imprimer"):
            self.assertContains(planner, text)
        self.assertNotContains(planner, "Clôturer")
        viewer = self.get("viewer", f"/orders/{o.pk}/")
        for text in ("Calculer", "Émettre", "Export CSV", "Annuler l'ordre"):
            self.assertNotContains(viewer, text)
        self.assertContains(self.get("manager", f"/orders/{o.pk}/"), "Annuler l'ordre")
        self.assertNotContains(self.get("manager", f"/orders/{o.pk}/"), "Émettre")

    def test_issued_order_is_locked_and_can_be_closed(self):
        o = self.order()
        services.issue_order(o)
        r = self.get("planner", f"/orders/{o.pk}/")
        self.assertContains(r, "Figé le")
        self.assertContains(r, "Clôturer")
        self.assertContains(r, "Annuler l'ordre")
        self.assertNotContains(r, ">Modifier<")
        self.assertNotContains(r, "Émettre")

    def test_pending_approval_disables_issue_with_the_reason_then_enables_it(self):
        SystemSetting.objects.create(key="approval_threshold_pct", value="1")
        o = self.order()
        services.issue_order(o)
        o.refresh_from_db()
        self.assertEqual(o.status, "pending_approval")
        r = self.get("planner", f"/orders/{o.pk}/")
        self.assertContains(r, "En attente de la décision de la direction.")
        self.assertRegex(r.content.decode(), r"<button[^>]*btn-primary-app[^>]*disabled")
        self.assertContains(r, "W-TOL")
        self.assertContains(r, "En attente")
        services.decide_approval(o.approvals.get(), "approved", "ok", User.objects.get(username="manager"))
        r = self.get("planner", f"/orders/{o.pk}/")
        self.assertNotRegex(r.content.decode(), r"<button[^>]*btn-primary-app[^>]*disabled")
        self.assertContains(r, "Approuvé")

    def test_requires_approval_changes_the_issue_label(self):
        SystemSetting.objects.create(key="approval_threshold_pct", value="1")
        o = self.order()
        self.assertContains(self.get("planner", f"/orders/{o.pk}/"), "Soumettre à l&#x27;approbation")

    def test_cancelled_order_shows_its_reason(self):
        o = self.order()
        services.issue_order(o)
        services.cancel_order(o, "Client annulé", User.objects.get(username="planner"))
        r = self.get("viewer", f"/orders/{o.pk}/")
        self.assertContains(r, "Ordre annulé")
        self.assertContains(r, "Client annulé")

    def test_closed_order_shows_the_variance_table(self):
        o = self.order()
        services.issue_order(o)
        services.close_order(o, {"SHEETS": "7000", "STEEL": "100000"})
        r = self.get("viewer", f"/orders/{o.pk}/")
        self.assertContains(r, "Consommation réelle et prévue")
        self.assertContains(r, "Clôturé")

    def test_line_check_card_words_hours_confirmation_and_machine_button(self):
        o = self.order(fmt=CanFormat.objects.get(code="1/2H OF", status="released"))
        checks = o.line_checks.all()
        r = self.get("methods", f"/orders/{o.pk}/")
        self.assertContains(r, "Contrôle de ligne")
        self.assertContains(r, "Détail des limites")
        warn = checks.filter(result="warning").exists()
        self.assertEqual("Enregistrer une confirmation fournisseur" in r.content.decode(), warn)
        if warn:
            self.assertContains(r, "has-warning")
            self.assertContains(r, "minimum")
            self.assertNotContains(self.get("planner", f"/orders/{o.pk}/"), "Enregistrer une confirmation fournisseur")

    def test_supplier_confirmation_turns_the_warning_into_a_muted_confirmed_state(self):
        o = self.order()
        if not o.line_checks.filter(result="warning").exists():
            self.skipTest("the preset format has no open line-check warning")
        machine = o.line_checks.filter(result="warning").first().machine
        SupplierConfirmation.objects.create(can_format=o.can_format, machine=machine, text="Validé par le fournisseur",
                                            confirmed_on="2026-01-01")
        services.calculate_order(o)
        r = self.get("viewer", f"/orders/{o.pk}/")
        self.assertContains(r, "Confirmé")
        self.assertContains(r, "Validé par le fournisseur")

    def test_warning_alerts_are_in_french(self):
        o = self.order(quantity=250000)
        o.frozen_results = {**o.frozen_results, "warnings": [
            {"code": "W-CAL-OPP", "level": "info", "message": "x", "data": {"n_geo": "112", "n_cal": "104"}},
            {"code": "W-EST", "level": "info", "message": "x", "data": {"code": "N2"}},
            {"code": "W-EST", "level": "info", "message": "x", "data": {"code": "POWDER"}},
            {"code": "W-ROUND", "level": "info", "message": "x", "data": {"codes": ["SHEETS"]}}]}
        o.save()
        html = self.get("viewer", f"/orders/{o.pk}/").content.decode()
        self.assertIn("112 flans tiennent géométriquement contre 104 étalonnés", html)
        self.assertIn("2 consommables au taux estimé", html)
        self.assertIn("bi-arrow-left-right", html)
        self.assertNotIn("Purchasing and calibration", html)

    def test_legacy_string_warnings_do_not_break_the_page(self):
        o = self.order()
        o.frozen_results = {**o.frozen_results, "warnings": ["Warn(code='W-X')"]}
        o.save()
        self.assertEqual(self.get("viewer", f"/orders/{o.pk}/").status_code, 200)

    # -- API wiring ---------------------------------------------------------------------------------
    def test_nesting_api_geometry_matches_the_stored_piece_count(self):
        o = self.order()
        j = self.get("viewer", f"/api/orders/{o.pk}/nesting/").json()
        self.assertEqual(set(j), {"body", "bottom_end", "top_lid"})
        self.assertEqual(len(j["body"]["pieces"]), int(o.frozen_results["summary"]["pieces_per_sheet"]))

    def test_preview_api_returns_a_french_text_for_every_warning(self):
        body = {"format": "1/2H OF", "quantity": 250000, "tolerance_pct": 0}
        j = self.client_for("planner").post("/api/calc/preview/", json.dumps(body), content_type="application/json").json()
        for w in j["warnings"]:
            self.assertTrue(w["text"])
            self.assertNotIn("Purchasing and calibration", w["text"])

    def test_tiny_quantity_is_a_blocking_error_with_french_text_not_a_server_error(self):
        body = {"format": self.fmt.pk, "quantity": 10}
        r = self.client_for("planner").post("/api/calc/preview/", json.dumps(body), content_type="application/json")
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["code"], "W-NOSHEET")
        self.assertIn("trop petite", r.json()["text"])
        o = self.order(calculate=False, quantity=10)
        flash = self.client_for("planner").post(f"/orders/{o.pk}/calculate/", follow=True)
        self.assertContains(flash, "W-NOSHEET")
        self.assertContains(flash, "trop petite")

    def test_rate_versions_are_listed_with_french_dates_and_bom_names_are_french(self):
        o = self.order()
        html = self.get("viewer", f"/orders/{o.pk}/").content.decode()
        self.assertRegex(html, r"<td>\d{2}/\d{2}/\d{4}</td>")
        for text in ("Feuilles de fer blanc", "Masse d&#x27;acier", "Fonds (", "Couvercles (", "Temps MetalStar 4"):
            self.assertIn(text, html)
        self.assertNotIn("Tinplate sheets", html)
        self.assertNotRegex(html, r"\d,\d{8,}")                 # no unrounded stored digits on screen


class PresenterTests(SimpleTestCase):
    def test_warning_texts(self):
        t = presenters.warning_text
        self.assertIn("recouvrement maximal", t("W-CAL-ERR", "error", "", {"n_geo": 100, "n_cal": 104, "w_max": "8.7"}).lower())
        self.assertIn("104", t("W-CAL-ERR", "error", "", {"n_geo": 100, "n_cal": 104}))
        self.assertEqual(t("W-NOFIT", "error", "en"), "Le flan ne tient pas sur la feuille.")
        self.assertEqual(t("W-UNKNOWN", "info", "kept"), "kept")
        both = t("W-TOL", "warning", "", {"reasons": ["tolerance", "scrap"], "tolerance_pct": "8", "scrap_pct": "9.5", "threshold_pct": "5"})
        self.assertIn("tolérance de 8 %", both)
        self.assertIn("rebut acier estimé de 9,5 %", both)
        self.assertIn("21,23 %", t("W-LINE-RATE", "info", "", {"line_utilisation": "0.2123"}))

    def test_estimated_warnings_fold_into_one_alert_and_line_warnings_are_left_to_the_card(self):
        cards = presenters.warning_cards([
            {"code": "W-EST", "level": "info", "data": {"code": "N2"}}, {"code": "W-LINE-SGS-SHEET", "level": "warning"},
            {"code": "W-TOL", "level": "warning", "data": {"reasons": ["scrap"], "scrap_pct": "9", "threshold_pct": "5"}}])
        self.assertEqual([c["code"] for c in cards], ["W-TOL", "W-EST"])
        self.assertEqual(len(presenters.warning_cards([{"code": "W-LINE-SGS-SHEET", "level": "warning"}], include_line=True)), 1)

    def test_loss_bar_sum_check(self):
        ok = SimpleNamespace(part="body", sheet_area_mm2=D(100), net_mm2=D(70), seam_mm2=D(5), trim_mm2=D(25), skeleton_mm2=D(0),
                             margin_mm2=D(0), net_kg=D(1), seam_kg=D(1), trim_kg=D(1), skeleton_kg=D(0), margin_kg=D(0),
                             calibration_flag="ok", n_geo=1, n_cal=None, pieces_per_sheet=1)
        bad = SimpleNamespace(**{**vars(ok), "part": "bottom_end", "trim_mm2": D(0), "margin_mm2": D(20), "skeleton_mm2": D(1)})
        a, b = presenters.loss_bars([ok, bad])
        self.assertTrue(a["balanced"])
        self.assertEqual([s["key"] for s in a["segments"]], ["net", "seam", "trim"])
        self.assertEqual(a["segments"][0]["pct"], D(70))
        self.assertFalse(b["balanced"])
        self.assertEqual([s["key"] for s in b["segments"]], ["net", "skeleton", "trim"])

    def test_trail_expression_substitutes_stored_inputs_without_the_unit_price(self):
        order = SimpleNamespace(quantity=250000, scrap_tolerance_pct=D(2), rate_versions={
            "COAT_INT_WHITE": {"id": 7, "effective_from": "2026-03-01", "unit_price": "999", "rate_value": "26"}})
        line = SimpleNamespace(line_no=3, code="COAT_INT_WHITE", formula_id="FS-9.2", trail={
            "rate_g_m2": "26", "coated_area_m2": "27778.5", "waste_pct": "3", "exclusion": False, "coil_scrap_pct": "2"})
        t = presenters.trail_views(order, [line])[3]
        self.assertEqual(t["expression"], "26 g/m² × 27\u202f778,5 m² ÷ 1 000 × (1 + 3 %)")
        self.assertEqual(t["version"], {"id": 7, "since": "01/03/2026"})
        self.assertNotIn("999", json.dumps(t))
        self.assertIn({"label": "Zone non imprimée appliquée", "value": "Non"}, t["inputs"])
        self.assertIn({"label": "Rebut de bobine (%)", "value": "2"}, t["inputs"])
