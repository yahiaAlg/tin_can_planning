"""End-to-end tests on the seeded database: roles, order lifecycle, price visibility, JSON endpoints, audit."""
import datetime
import io
import json
from decimal import Decimal as D
from unittest import mock

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.http import HttpResponse
from django.db import transaction
from django.test import Client, TestCase

from catalog.models import MaterialRate, SteelSheet
from core.models import AuditLog, SystemSetting
from formats import utils as format_utils
from formats.models import CanFormat
from planning import services
from planning.models import BOMLine, ProductionOrder

RENDER_TARGETS = ["core.http.render", "accounts.views.render", "core.views.render", "catalog.views.render",
                  "formats.views.render", "planning.views.render"]
ROLES = ("admin", "methods", "planner", "purchasing", "manager", "viewer")


class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        cls.users = {}
        for role in ROLES:
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()
            cls.users[role] = u

    def setUp(self):
        self.ctx = {}

        def fake_render(request, template, context=None, **kw):
            self.ctx.update(template=template, **(context or {}))
            return HttpResponse(template)
        for target in RENDER_TARGETS:
            patcher = mock.patch(target, fake_render)
            patcher.start()
            self.addCleanup(patcher.stop)

    def client_for(self, role):
        c = Client()
        c.force_login(self.users[role])
        return c

    def new_order(self, **kw):
        fmt = CanFormat.objects.get(code=kw.pop("code", "1/2H OF"), status="released")
        return ProductionOrder.objects.create(can_format=fmt, quantity=kw.pop("quantity", 1_000_000),
                                              created_by=self.users["planner"], **kw)

    # ---- access -----------------------------------------------------------------------------
    def test_anonymous_is_sent_to_login(self):
        r = Client().get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/accounts/login/", r.url)

    def test_role_matrix(self):
        cases = [("viewer", "/sheets/", 200), ("viewer", "/sheets/new/", 403), ("planner", "/sheets/new/", 403),
                 ("methods", "/sheets/new/", 200), ("planner", "/orders/new/", 200), ("methods", "/orders/new/", 403),
                 ("viewer", "/audit/", 403), ("manager", "/audit/", 200), ("planner", "/settings/", 403),
                 ("admin", "/settings/", 200), ("purchasing", "/formats/new/", 403), ("planner", "/approvals/", 403),
                 ("manager", "/approvals/", 200)]
        for role, path, status in cases:
            self.assertEqual(self.client_for(role).get(path).status_code, status, f"{role} {path}")

    def test_login_and_failed_login_are_audited(self):
        c = Client()
        c.post("/accounts/login/", {"username": "viewer", "password": "bad"})
        self.assertTrue(AuditLog.objects.filter(action_type="failed_login").exists())
        self.assertEqual(c.post("/accounts/login/", {"username": "viewer", "password": "pw"}).status_code, 302)
        self.assertTrue(AuditLog.objects.filter(action_type="login").exists())

    # ---- seed ---------------------------------------------------------------------------------
    def test_seed_is_idempotent_and_price_free(self):
        before = SteelSheet.objects.count()
        call_command("seed_initial_data", stdout=io.StringIO())
        self.assertEqual(SteelSheet.objects.count(), before)
        self.assertEqual(CanFormat.objects.filter(status="released").count(), 4)
        self.assertFalse(MaterialRate.objects.exclude(unit_price=None).exists())

    # ---- catalog -------------------------------------------------------------------------------
    def test_purchasing_price_versions_and_visibility(self):
        steel = MaterialRate.objects.get(code="STEEL")
        self.assertEqual(self.client_for("methods").get(f"/rates/{steel.pk}/price/").status_code, 403)
        r = self.client_for("purchasing").post(f"/rates/{steel.pk}/price/", {
            "unit_price": "100", "currency": "DZD", "effective_from": "2026-01-01"})
        self.assertEqual(r.status_code, 302)
        steel.refresh_from_db()
        self.assertEqual((steel.status, str(steel.effective_to)), ("superseded", "2025-12-31"))
        self.client_for("viewer").get("/rates/")
        self.assertTrue(all(r.unit_price is None for g in self.ctx["groups"].values() for r in g))
        self.client_for("purchasing").get("/rates/")
        self.assertTrue(any(r.unit_price is not None for g in self.ctx["groups"].values() for r in g))

    def test_duplicate_sheet_warning_path(self):
        r = self.client_for("methods").post("/sheets/new/", {
            "code": "15", "nature": "eccs", "thickness_mm": "0.16", "width_mm": "952", "length_mm": "926",
            "default_supply": "coil", "coil_trim_mm": "0", "is_active": "on"})
        self.assertEqual(r.status_code, 302)          # allowed (other nature); warned through messages

    # ---- formats -------------------------------------------------------------------------------
    def test_format_release_gate_and_versions(self):
        fmt = CanFormat.objects.get(code="1/2H OF")
        r = self.client_for("methods").post(f"/formats/{fmt.pk}/new-version/")
        v2 = CanFormat.objects.get(code="1/2H OF", version=2)
        self.assertEqual((r.status_code, v2.status, v2.consumables.count(), v2.routing.count()), (302, "draft", 4, 7))
        v2.calibration.expected = {"SHEETS": 1}                       # a wrong printed value must fail
        v2.calibration.save()
        self.client_for("methods").post(f"/formats/{v2.pk}/release/")
        v2.refresh_from_db()
        self.assertEqual(v2.status, "draft")
        fmt.refresh_from_db()
        fmt.height_mm = D("102")
        with self.assertRaises(ValidationError):
            fmt.save()                                                # released format is read-only
        orders = self.client_for("planner").get("/orders/new/")
        self.assertNotIn(v2, orders.context["form"].fields["can_format"].queryset) if hasattr(orders, "context") and orders.context else None
        self.assertNotIn(v2.pk, list(self.ctx["form"].fields["can_format"].queryset.values_list("pk", flat=True)))

    # ---- orders --------------------------------------------------------------------------------
    def test_order_lifecycle_with_approval_and_freeze(self):
        planner, manager = self.client_for("planner"), self.client_for("manager")
        r = planner.post("/orders/new/", {"can_format": CanFormat.objects.get(code="1/2H OF").pk, "quantity": "250000",
                                           "scrap_tolerance_pct": "8", "nesting_layout": "straight",
                                           "rounding_mode": "purchasing"})
        order = ProductionOrder.objects.get()
        self.assertEqual((r.status_code, order.reference[:3]), (302, "OF-"))
        planner.post(f"/orders/{order.pk}/calculate/")
        order.refresh_from_db()
        self.assertEqual(order.status, "calculated")
        SystemSetting.objects.create(key="approval_threshold_pct", value="5")
        planner.post(f"/orders/{order.pk}/issue/")
        order.refresh_from_db()
        self.assertEqual(order.status, "pending_approval")
        approval = order.approvals.get()
        self.assertEqual(self.client_for("planner").post(f"/approvals/{approval.pk}/", {"decision": "approved"}).status_code, 403)
        planner.post(f"/orders/{order.pk}/issue/")                    # no approval yet
        order.refresh_from_db()
        self.assertEqual(order.status, "pending_approval")
        manager.post(f"/approvals/{approval.pk}/", {"decision": "approved", "comment": "ok"})
        planner.post(f"/orders/{order.pk}/issue/")
        order.refresh_from_db()
        self.assertEqual((order.status, order.is_frozen), ("issued", True))
        # frozen: no edit, no recalculation, no delete, BOM prices may still change
        planner.post(f"/orders/{order.pk}/edit/", {"can_format": order.can_format_id, "quantity": "1",
                                                    "scrap_tolerance_pct": "0", "nesting_layout": "straight",
                                                    "rounding_mode": "purchasing"})
        order.refresh_from_db()
        self.assertEqual(order.quantity, 250000)
        with self.assertRaises(ValidationError):
            services.calculate_order(order)
        with self.assertRaises(ValidationError), transaction.atomic():   # savepoint: delete runs in an atomic block
            order.delete()
        line = order.bom_lines.get(code="SHEETS")
        line.unit_price = D("1")
        line.save()
        line.designation = "changed"
        with self.assertRaises(ValidationError):
            line.save()
        # TC-13: a later rate change leaves the issued BOM unchanged
        before = order.bom_lines.get(code="COAT_INT_WHITE").total_qty
        MaterialRate.objects.create(code="COAT_INT_WHITE", category="coating", designation="x", rate_value=30,
                                    rate_unit="g_per_m2", effective_from=datetime.date(2026, 12, 1))
        self.assertEqual(order.bom_lines.get(code="COAT_INT_WHITE").total_qty, before)
        newer = self.new_order()
        services.calculate_order(newer)
        self.assertGreater(newer.bom_lines.get(code="COAT_INT_WHITE").total_qty, before / 5)
        # cancel needs a reason once issued; closure shows the variance
        self.assertEqual(manager.post(f"/orders/{order.pk}/cancel/", {"reason": ""}).status_code, 200)
        planner.post(f"/orders/{order.pk}/close/", {"SHEETS": "7000"})
        order.refresh_from_db()
        self.assertEqual(order.status, "closed")
        planner.get(f"/orders/{order.pk}/")
        self.assertEqual(self.ctx["variance"][0]["variance"], D("7000") - order.bom_lines.get(code="SHEETS").total_qty)

    def test_rejection_returns_to_draft(self):
        SystemSetting.objects.create(key="approval_threshold_pct", value="1")
        order = self.new_order(scrap_tolerance_pct=D("3"))
        services.calculate_order(order)
        order.refresh_from_db()
        services.issue_order(order)
        order.refresh_from_db()
        self.assertEqual(order.status, "pending_approval")
        self.client_for("manager").post(f"/approvals/{order.approvals.get().pk}/", {"decision": "rejected"})
        order.refresh_from_db()
        self.assertEqual(order.status, "draft")

    def test_invalid_transitions_and_inputs(self):
        order = self.new_order()
        order.status = "issued"
        with self.assertRaises(ValidationError):
            order.save()
        r = self.client_for("planner").post("/orders/new/", {"can_format": order.can_format_id, "quantity": "0",
                                                              "scrap_tolerance_pct": "0", "nesting_layout": "straight",
                                                              "rounding_mode": "calibration"})
        self.assertEqual(r.status_code, 200)

    def test_price_visibility_on_orders_and_csv(self):
        MaterialRate.objects.filter(code="STEEL").update(unit_price=D("100"))
        order = self.new_order()
        services.calculate_order(order)
        for role, visible_prices, visible_costs in (("planner", False, False), ("manager", False, True),
                                                    ("purchasing", True, True)):
            self.client_for(role).get(f"/orders/{order.pk}/")
            self.assertEqual(any(l.unit_price is not None for l in self.ctx["lines"]), visible_prices, role)
            self.assertEqual(any(l.amount is not None for l in self.ctx["lines"]), visible_costs, role)
        self.assertEqual(self.client_for("viewer").get(f"/orders/{order.pk}/bom.csv").status_code, 403)
        head = lambda role: self.client_for(role).get(f"/orders/{order.pk}/bom.csv").content.decode().splitlines()[0]
        self.assertEqual((head("planner").count(","), head("purchasing").count(",")), (5, 7))

    def test_print_page_is_an_audited_export(self):
        order = self.new_order()
        services.calculate_order(order)
        n = AuditLog.objects.filter(action_type="export").count()
        self.client_for("planner").get(f"/orders/{order.pk}/print/")
        self.assertEqual(AuditLog.objects.filter(action_type="export").count(), n + 1)
        self.assertEqual(self.ctx["company"].name, "K-PLAST")

    # ---- JSON endpoints -------------------------------------------------------------------------
    def post_json(self, role, url, body):
        return self.client_for(role).post(url, json.dumps(body), content_type="application/json")

    def test_preview_api(self):
        body = {"format": "1/2H OF", "quantity": 250000, "tolerance_pct": 0, "rounding_mode": "purchasing"}
        r = self.post_json("viewer", "/api/calc/preview/", body)
        j = r.json()
        self.assertEqual((r.status_code, j["sheets"], j["cost"]), (200, "6945", None))
        self.assertNotIn("unit_price", j["bom"][0])
        self.assertEqual(Client().post("/api/calc/preview/", json.dumps(body), content_type="application/json").status_code, 401)
        self.assertEqual(self.post_json("planner", "/api/calc/preview/", {"format": "none", "quantity": 1}).status_code, 400)
        self.assertEqual(self.post_json("planner", "/api/calc/preview/", {"format": "1/2H OF", "quantity": -1}).status_code, 400)

    def test_nesting_line_check_psf_geometry_and_report_apis(self):
        order = self.new_order()
        services.calculate_order(order)
        pl = self.client_for("planner")
        self.assertEqual(len(pl.get(f"/api/orders/{order.pk}/nesting/").json()["body"]["pieces"]), 36)
        self.assertEqual({c["machine"] for c in pl.get(f"/api/orders/{order.pk}/line-check/").json()["checks"]},
                         {"HL1200", "SGS120", "MS4"})
        sheet = SteelSheet.objects.get(code="04")
        psf = pl.get(f"/api/psf/?family=V&sheet={sheet.pk}&nature=1&ref_type=1&cut_code=21&phase=2&execution=3").json()
        self.assertEqual(psf["code"], "V04112123")
        geo = self.post_json("methods", "/api/formats/geometry/", {
            "sheet": sheet.pk, "diameter_mm": "73", "height_mm": "101", "seam_overlap_mm": "10",
            "calibrated_flans_per_sheet": 36}).json()
        self.assertEqual((geo["n_geo"], geo["flag"]), (27, "error"))
        self.assertEqual(pl.get("/api/reports/cost-summary/").status_code, 403)
        self.assertEqual(self.client_for("manager").get("/api/reports/cost-summary/").status_code, 200)
        self.assertGreater(len(pl.get("/api/reports/scrap-breakdown/").json()["rows"]), 0)

    # ---- settings, users, audit -----------------------------------------------------------------
    def test_settings_company_users(self):
        admin = self.client_for("admin")
        r = admin.post("/settings/", {"steel_density_kg_m3": "7850", "strap_m_per_pallet": "11.2",
                                      "film_g_per_pallet": "355", "default_rounding_mode": "purchasing",
                                      "default_scrap_tolerance_pct": "2", "approval_threshold_pct": ""})
        self.assertEqual(r.status_code, 302)
        self.assertFalse(SystemSetting.objects.filter(key="approval_threshold_pct").exists())
        self.client_for("planner").get("/orders/new/")
        self.assertEqual(D(str(self.ctx["form"].fields["scrap_tolerance_pct"].initial)), 2)
        r = admin.post("/settings/company/", {"name": "K-PLAST", "department_name": "Bureau des Méthodes",
                                              "country": "Algérie", "tva_rate": "19.00", "currency": "DZD", "nif": "123"})
        self.assertEqual(r.status_code, 302)
        admin.post("/accounts/users/new/", {"username": "newbie", "password1": "Sup3r-secret!",
                                            "password2": "Sup3r-secret!", "role": "planner"})
        self.assertEqual(User.objects.get(username="newbie").profile.role, "planner")

    def test_audit_trail(self):
        order = self.new_order()
        services.calculate_order(order, self.users["planner"])
        self.assertTrue(AuditLog.objects.filter(action_type="calculate", entity_reference=order.reference).exists())
        entry = AuditLog.objects.first()
        entry.detail_json = {"x": 1}
        with self.assertRaises(ValidationError):
            entry.save()
        with self.assertRaises(ValidationError):
            AuditLog.objects.all().delete()
        self.assertEqual(self.client_for("viewer").get("/audit/").status_code, 403)
