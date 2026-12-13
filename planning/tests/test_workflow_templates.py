"""Approvals, cancel, close and print-specification pages rendered for real."""
import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase

from core.models import SystemSetting
from formats.models import CanFormat
from planning import services
from planning.models import PrintSpec, ProductionOrder

ROLES = ("admin", "methods", "planner", "purchasing", "manager", "viewer")


class WorkflowPages(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ROLES:
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()
        cls.fmt = CanFormat.objects.get(code="1/2H OF", status="released")

    def c(self, role):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c

    def order(self, **kw):
        o = ProductionOrder.objects.create(can_format=self.fmt, quantity=250000, created_by=User.objects.get(username="planner"), **kw)
        services.calculate_order(o)
        o.refresh_from_db()
        return o

    def pending(self):
        SystemSetting.objects.create(key="approval_threshold_pct", value="1")
        o = self.order()
        services.issue_order(o)
        o.refresh_from_db()
        return o, o.approvals.get()

    # -- approvals ----------------------------------------------------------------------------------
    def test_approval_list_is_for_manager_and_admin_only(self):
        for role in ROLES:
            self.assertEqual(self.c(role).get("/approvals/").status_code, 200 if role in ("admin", "manager") else 403, role)

    def test_approval_list_empty_and_with_a_pending_order(self):
        r = self.c("manager").get("/approvals/")
        self.assertContains(r, "Aucune approbation en attente")
        o, a = self.pending()
        r = self.c("manager").get("/approvals/")
        for text in (o.reference, "Rebut acier", "Seuil d'approbation", "Examiner", f"/approvals/{a.pk}/", "1,00"):
            self.assertContains(r, text)
        self.assertContains(self.c("admin").get("/approvals/"), "Modifier dans les paramètres")

    def test_approval_form_shows_figures_alerts_and_both_buttons(self):
        o, a = self.pending()
        r = self.c("manager").get(f"/approvals/{a.pk}/")
        for text in ("Approbation de " + o.reference, "Approuver", "Rejeter", "W-TOL", "rebut acier estimé", "Voir l'ordre"):
            self.assertContains(r, text)
        self.assertContains(r, 'name="decision" value="approved"')
        self.assertContains(r, 'name="decision" value="rejected"')
        self.assertEqual(self.c("planner").get(f"/approvals/{a.pk}/").status_code, 403)

    def test_approving_then_the_planner_can_issue(self):
        o, a = self.pending()
        r = self.c("manager").post(f"/approvals/{a.pk}/", {"decision": "approved", "comment": "ok"}, follow=True)
        self.assertRedirects(r, "/approvals/")
        self.assertContains(r, "Aucune approbation en attente")
        self.c("planner").post(f"/orders/{o.pk}/issue/")
        o.refresh_from_db()
        self.assertEqual(o.status, "issued")
        self.assertContains(self.c("viewer").get(f"/orders/{o.pk}/"), "ok")           # the comment is on the order page

    def test_rejecting_returns_the_order_to_draft(self):
        o, a = self.pending()
        self.c("manager").post(f"/approvals/{a.pk}/", {"decision": "rejected", "comment": "trop de chute"})
        o.refresh_from_db()
        self.assertEqual(o.status, "draft")
        self.assertContains(self.c("viewer").get(f"/orders/{o.pk}/"), "Rejeté")
        self.assertEqual(self.c("manager").get(f"/approvals/{a.pk}/").status_code, 404)    # decided: no second decision

    def test_invalid_decision_rerenders_with_the_error(self):
        o, a = self.pending()
        r = self.c("manager").post(f"/approvals/{a.pk}/", {"decision": "maybe"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "field-error")

    # -- cancel -------------------------------------------------------------------------------------
    def test_cancel_page_reason_is_optional_before_issue_and_required_after(self):
        o = self.order()
        r = self.c("planner").get(f"/orders/{o.pk}/cancel/")
        self.assertContains(r, "facultatif")
        self.assertNotContains(r, 'class="req"')
        services.issue_order(o)
        r = self.c("manager").get(f"/orders/{o.pk}/cancel/")
        self.assertContains(r, "exige un motif")
        self.assertContains(r, 'class="req"')
        bad = self.c("manager").post(f"/orders/{o.pk}/cancel/", {"reason": ""})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, "field-error")
        ok = self.c("manager").post(f"/orders/{o.pk}/cancel/", {"reason": "Commande client retirée"}, follow=True)
        self.assertContains(ok, "Ordre annulé")
        self.assertContains(ok, "Commande client retirée")
        self.assertEqual(self.c("viewer").get(f"/orders/{o.pk}/cancel/").status_code, 403)

    def test_draft_order_cancels_without_reason(self):
        o = self.order()
        self.c("planner").post(f"/orders/{o.pk}/cancel/", {"reason": ""})
        o.refresh_from_db()
        self.assertEqual(o.status, "cancelled")

    # -- close --------------------------------------------------------------------------------------
    def test_close_page_lists_purchasable_lines_only_with_french_names(self):
        o = self.order()
        services.issue_order(o)
        r = self.c("planner").get(f"/orders/{o.pk}/close/")
        html = r.content.decode()
        for text in ("Clôturer " + o.reference, "Feuilles de fer blanc", "Palettes", "Prévu", "Réel"):
            self.assertIn(text, html)
        self.assertNotIn("HOURS_", html)
        for code in ("STEEL_NET", "STEEL_SEAM", "STEEL_TRIM"):     # loss detail is never entered
            self.assertNotIn(f'name="{code}"', html)
        self.assertIn('name="SHEETS"', html)
        self.assertNotIn("Tinplate", html)
        self.assertEqual(self.c("viewer").get(f"/orders/{o.pk}/close/").status_code, 403)

    def test_close_requires_one_quantity_then_variance_is_shown(self):
        o = self.order()
        services.issue_order(o)
        bad = self.c("planner").post(f"/orders/{o.pk}/close/", {})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, "au moins une quantité réelle")
        ok = self.c("planner").post(f"/orders/{o.pk}/close/", {"SHEETS": "7000", "PALLET": "70"}, follow=True)
        self.assertContains(ok, "Consommation réelle et prévue")
        self.assertContains(ok, "Clôturé")
        self.assertContains(ok, "Feuilles de fer blanc")

    def test_close_page_keeps_typed_values_after_an_error(self):
        o = self.order()
        services.issue_order(o)
        bad = self.c("planner").post(f"/orders/{o.pk}/close/", {"SHEETS": "-5"})
        self.assertEqual(bad.status_code, 200)
        self.assertContains(bad, 'value="-5"')
        self.assertContains(bad, "field-error")

    # -- print specifications -----------------------------------------------------------------------
    def test_printspec_list_form_and_sidebar_link(self):
        for role in ROLES:
            r = self.c(role).get("/print-specs/")
            self.assertEqual(r.status_code, 200, role)
            self.assertContains(r, "Aucune spécification d'impression", msg_prefix=role)
            self.assertContains(r, "Spécifications d'impression", msg_prefix=role)
        self.assertContains(self.c("planner").get("/print-specs/"), "Nouvelle spécification")
        self.assertNotContains(self.c("viewer").get("/print-specs/"), "Nouvelle spécification")
        self.assertEqual(self.c("viewer").get("/print-specs/new/").status_code, 403)
        self.assertContains(self.c("planner").get("/print-specs/new/"), "Taux d&#x27;encre")

    def test_printspec_create_edit_and_listing_shows_empty_ink_rate_as_a_dash(self):
        c = self.c("planner")
        r = c.post("/print-specs/new/", {"reference": "PS-1", "customer": "ACME", "ink_count": 4, "seam_exclusion_mm": "5",
                                          "has_overprint": "on", "exclusion_ink": "on", "waste_internal_pct": "2",
                                          "waste_external_pct": "0", "waste_ink_pct": "0", "waste_overprint_pct": "0"})
        self.assertEqual(r.status_code, 302)
        spec = PrintSpec.objects.get()
        self.assertIsNone(spec.ink_rate_g_per_m2)
        page = c.get("/print-specs/")
        self.assertContains(page, "PS-1")
        self.assertContains(page, "ACME")
        self.assertContains(page, f"/print-specs/{spec.pk}/")
        self.assertContains(c.get(f"/print-specs/{spec.pk}/"), 'value="PS-1"')
        c.post(f"/print-specs/{spec.pk}/", {"reference": "PS-1", "customer": "Autre", "ink_count": 4, "seam_exclusion_mm": "5",
                                             "waste_internal_pct": "0", "waste_external_pct": "0", "waste_ink_pct": "0",
                                             "waste_overprint_pct": "0"})
        spec.refresh_from_db()
        self.assertEqual(spec.customer, "Autre")

    def test_order_form_links_to_the_new_specification_page(self):
        self.assertContains(self.c("planner").get("/orders/new/"), "/print-specs/new/")
