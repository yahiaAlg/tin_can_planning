"""v1.5 features end to end on the seeded database: 7-phase pages, rate profiles, order options, preview API."""
import io
import json
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import Client, TestCase

from catalog.models import MachineRateProfile, MachineSpec
from formats.models import CanFormat
from planning import reports, services
from planning.forms import ClosureForm
from planning.models import ProductionOrder


class V15Tests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        cls.admin = User.objects.create_user("adm", password="pw")
        cls.admin.profile.role = "admin"
        cls.admin.profile.save()
        cls.fmt = CanFormat.objects.get(code="1/2H OF", status="released")

    def setUp(self):
        self.c = Client()
        self.c.force_login(self.admin)

    def order(self, **kw):
        o = ProductionOrder.objects.create(can_format=self.fmt, quantity=1_000_000, created_by=self.admin, **kw)
        services.calculate_order(o, self.admin)
        return o

    # ---- pages ---------------------------------------------------------------------------
    def test_pages_render_for_coil_and_bundle(self):
        for supply in ("coil", "bundle"):
            o = self.order(supply_form=supply)
            for url in (f"/orders/{o.pk}/", f"/orders/{o.pk}/print/", f"/orders/{o.pk}/edit/"):
                self.assertEqual(self.c.get(url).status_code, 200, url)
        for url in ("/machines/", "/sheets/", "/ends/", "/orders/new/", f"/formats/{self.fmt.pk}/routing/",
                    "/reports/line-check/", "/reports/consumption/"):
            self.assertEqual(self.c.get(url).status_code, 200, url)

    def test_bundle_order_strikes_phase_one_and_has_no_hengli_check(self):
        o = self.order(supply_form="bundle")
        self.assertFalse(o.line_checks.filter(machine__code="HL1200").exists())
        html = self.c.get(f"/orders/{o.pk}/").content.decode()
        self.assertIn("is-skipped", html)
        coil = self.order(supply_form="coil")
        self.assertTrue(coil.line_checks.filter(machine__code="HL1200", check_code="LIM-1").exists())
        self.assertNotIn("is-skipped", self.c.get(f"/orders/{coil.pk}/").content.decode())

    def test_order_freezes_profiles_and_supply(self):
        o = self.order(supply_form="bundle")
        s = o.frozen_results["summary"]
        self.assertEqual(s["supply_form"], "bundle")
        self.assertEqual({k for k in s["profiles"]}, {"MS4", "SGS120"})

    # ---- profiles ------------------------------------------------------------------------
    def test_profile_create_edit_archive_delete(self):
        m = MachineSpec.objects.get(code="SGS120")
        r = self.c.post(f"/machines/{m.pk}/profiles/new/", {
            "label": "Mesuré atelier", "strokes_per_min": "120", "strokes_per_sheet_mode": "derived",
            "source": "measured", "is_active": "on"})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        p = MachineRateProfile.objects.get(machine=m, label="Mesuré atelier")
        self.assertFalse(p.is_default)
        self.assertEqual(self.c.post(f"/profiles/{p.pk}/archive/").status_code, 302)
        p.refresh_from_db()
        self.assertFalse(p.is_active)
        self.assertEqual(self.c.post(f"/profiles/{p.pk}/delete/").status_code, 302)
        self.assertFalse(MachineRateProfile.objects.filter(pk=p.pk).exists())

    def test_default_profile_cannot_be_deleted_or_archived(self):
        d = MachineRateProfile.objects.get(machine__code="MS4", is_default=True)
        self.c.post(f"/profiles/{d.pk}/delete/")
        self.c.post(f"/profiles/{d.pk}/archive/")
        d.refresh_from_db()
        self.assertTrue(d.is_active)
        self.assertTrue(MachineRateProfile.objects.filter(pk=d.pk).exists())

    def test_profile_used_by_an_issued_order_is_locked(self):
        o = self.order()
        used = MachineRateProfile.objects.get(machine__code="SGS120", is_default=True)
        self.assertFalse(used.is_locked())                       # calculated, not issued
        services.issue_order(o, self.admin)
        used.refresh_from_db()
        self.assertTrue(used.is_locked())
        used.max_sheets_per_hour = D("999")
        with self.assertRaises(ValidationError):
            used.full_clean(); used.save()

    # ---- order options -------------------------------------------------------------------
    def test_order_profile_selection_changes_hours(self):
        m = MachineSpec.objects.get(code="SGS120")
        slow = MachineRateProfile.objects.create(machine=m, label="Lent", strokes_per_min=D("60"),
                                                 strokes_per_sheet_mode="derived", source="measured")
        base = self.order().frozen_results["summary"]["machine_hours"]["SGS120"]
        o = self.order(rate_profiles={"SGS120": slow.pk})
        hours = o.frozen_results["summary"]["machine_hours"]["SGS120"]
        self.assertGreater(D(str(hours)), D(str(base)))
        self.assertEqual(o.frozen_results["summary"]["profiles"]["SGS120"]["label"], "Lent")

    def test_order_form_saves_the_new_fields(self):
        r = self.c.post("/orders/new/", {"can_format": self.fmt.pk, "quantity": "100000", "scrap_tolerance_pct": "0",
                                         "nesting_layout": "straight", "rounding_mode": "calibration",
                                         "supply_form": "bundle", "bottom_end_source": "stamped",
                                         "top_lid_source": "", "coil_trim_mm": ""})
        self.assertEqual(r.status_code, 302, getattr(r, "context", None) and r.context["form"].errors)
        o = ProductionOrder.objects.latest("pk")
        self.assertEqual((o.supply_form, o.bottom_end_source, o.top_lid_source), ("bundle", "stamped", ""))

    # ---- preview API ---------------------------------------------------------------------
    def post(self, body):
        return self.c.post("/api/calc/preview/", json.dumps(body), content_type="application/json")

    def test_preview_accepts_options_and_rejects_bad_ones(self):
        ok = self.post({"format": self.fmt.pk, "quantity": 100000, "supply_form": "bundle"})
        self.assertEqual(ok.status_code, 200)
        self.assertNotIn("HL1200", ok.json()["machine_hours"])
        self.assertIn("HL1200", self.post({"format": self.fmt.pk, "quantity": 100000}).json()["machine_hours"])
        self.assertEqual(self.post({"format": self.fmt.pk, "quantity": 1, "supply_form": "pallet"}).status_code, 400)
        self.assertEqual(self.post({"format": self.fmt.pk, "quantity": 1, "coil_trim_mm": "-3"}).status_code, 400)
        self.assertEqual(self.post({"format": self.fmt.pk, "quantity": 1, "rate_profiles": {"MS4": 99999}}).status_code, 400)

    # ---- coil loss, coil closure, stamped-end steel ----------------------------------------
    def coil_order(self, **kw):
        sheet = self.fmt.sheet
        type(sheet).objects.filter(pk=sheet.pk).update(coil_trim_mm=12)
        self.fmt = CanFormat.objects.get(pk=self.fmt.pk)
        return self.order(supply_form="coil", **kw)

    def test_coil_loss_is_in_every_scrap_figure(self):
        o = self.coil_order()
        steel = o.frozen_results["summary"]["steel_kg"]
        net, coil, gross = (float(steel[k]) for k in ("net", "coil", "gross"))
        self.assertAlmostEqual(coil - gross, 388, delta=2)
        self.assertAlmostEqual(float(o.frozen_results["summary"]["scrap_pct"]), (coil - net) / coil * 100, places=4)
        self.assertAlmostEqual(float(o.loss_breakdowns.get(part="body").coil_kg), coil - gross, places=2)
        row = reports.scrap_breakdown(self.admin)["by_format"][0]
        self.assertAlmostEqual(float(row["coil"]), coil - gross, places=2)
        self.assertContains(self.c.get("/reports/scrap-breakdown/"), "Bobine (kg)")
        self.assertEqual(self.c.get("/").status_code, 200)

    def test_coil_order_closes_with_sheet_and_coil_actuals(self):
        o = self.coil_order()
        services.issue_order(o, self.admin)
        if o.status == "pending_approval":
            self.skipTest("approval threshold configured")
        self.assertContains(self.c.get(f"/orders/{o.pk}/close/"), "STEEL_COIL_TOTAL")
        r = self.c.post(f"/orders/{o.pk}/close/", {"STEEL": "31000", "STEEL_COIL_TOTAL": "31500"})
        self.assertEqual(r.status_code, 302)
        o.refresh_from_db()
        v = {x["code"]: x for x in services.bom_variance(o)}
        self.assertEqual(set(v), {"STEEL", "STEEL_COIL_TOTAL"})
        self.assertEqual(v["STEEL_COIL_TOTAL"]["planned"], services.planned_coil_kg(o))
        self.assertContains(self.c.get(f"/orders/{o.pk}/"), "Acier consommé en bobine")

    def test_bundle_order_has_no_coil_entry(self):
        o = self.order(supply_form="bundle")
        self.assertNotIn("STEEL_COIL_TOTAL", ClosureForm(order=o).fields)

    def test_stamped_end_has_a_steel_line_and_no_piece_cost(self):
        o = self.order(bottom_end_source="stamped")
        line = o.bom_lines.get(code="END_STEEL_B")
        self.assertAlmostEqual(float(line.trail["sheet_steel_kg"]), 9091 * 1.16649, delta=2)   # TC-33 sheet count
        self.assertGreaterEqual(line.total_qty, 10604)
        self.assertFalse(o.bom_lines.filter(code="END_STEEL_L").exists())
        self.assertIsNone(o.bom_lines.get(code="ENDS_BOTTOM").amount)
        for url in (f"/orders/{o.pk}/", f"/orders/{o.pk}/print/?variant=purchasing"):
            self.assertContains(self.c.get(url), "Acier des fonds emboutis")
