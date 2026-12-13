"""Acceptance tests of the pure calculation engine against the figures of the specification."""
import dataclasses
import random
from decimal import Decimal as D

from django.test import SimpleTestCase

from planning.engine import CalculationError, plan_order
from planning.engine import calibration, ends, geometry, nesting
from planning.engine.types import EndIn, FormatIn, MachineIn, OrderOptions, PrintIn, ProfileIn, RateSet, SheetIn


def S(c, t, W, L):
    return SheetIn(c, D(t), D(W), D(L))


END_SHEET = S("end", "0.19", "870", "899")
MACHINES = {
    "HL1200": MachineIn("HL1200", {"coil_width_mm": [500, 1200], "sheet_length_mm": [500, 1200], "thickness_mm": [0.125, 0.525]},
                        ProfileIn(1, "HL1200", "Catalogue", line_speed_m_min=D(56))),
    "MS4": MachineIn("MS4", {"piece_short_mm": [510, 1000], "piece_long_mm": [710, 1200], "thickness_mm": [0.12, 0.40],
                             "print_area_mm": [995, 1200]},
                     ProfileIn(2, "MS4", "Catalogue", max_sheets_per_hour=D(8500))),
    "SGS120": MachineIn("SGS120", {"sheet_width_mm": [650, 1150], "sheet_length_mm": [450, 1100], "thickness_mm": [0.14, 0.40],
                                   "diameter_mm": [45, 360], "blank_height_mm": [45, 550], "strips": [2, 20]},
                        ProfileIn(3, "SGS120", "Catalogue, maximum", max_sheets_per_hour=D(1800), strokes_per_min=D(150))),
}
RATES = RateSet(coating_g_m2={"COAT_INT_WHITE": D(26), "COAT_EXT_WHITE": D(22), "COAT_OVERPRINT": D(13)}, machines=MACHINES)


def fmt(code, d, h, sheet, w, n, cpp, pads, rates, jc=("0.058", "0.083")):
    end = lambda j: EndIn("end", D(d), END_SHEET, None, None, D(j))
    n2, sv, pw, cu = rates
    return FormatIn(code, D(d), D(h), sheet, D(w), D(0), n, cpp, pads, end(jc[0]), end(jc[1]), "manual",
                    {"N2": D(n2), "SEAM_VARNISH": D(sv), "POWDER": D(pw), "CU_WIRE": D(cu)})


P = {
    "1/2H": fmt("1/2H OF", 73, 101, S("04", "0.16", "952", "926"), "8", 36, 3456, 13, ("0.000236", "0.030", "0.106", "1.353")),
    "4/4": fmt("4/4 ON", 99, 109, S("06", "0.17", "919", "942"), "2.9", 24, 1716, 12, ("0.000284", "0.030", "0.110", "1.389")),
    "1/6": fmt("1/6 OF", 52, 73, S("02", "0.15", "926", "1000"), "3.3", 72, 9350, 18, ("0.000195", "0.021", "0.076", "0.970")),
    "THON": fmt("Thon", 65, 29, S("01", "0.15", "854", "827"), "9.2", 104, 13320, 38, ("0.000081", "0.009", "0.052", "0.4075")),
}


def run(key, Q=1_000_000, mode="calibration", tau=0, rates=RATES, print_spec=None, **kw):
    f = kw.pop("fmt", P[key])
    return plan_order(f, Q, D(tau), "straight", mode, print_spec, rates, **kw)


def totals(r):
    return {l.code: l for l in r.bom_lines}


class PresetFigures(SimpleTestCase):
    EXPECTED = {   # sheets, N2, varnish, powder, copper, pallets, pads, strap, film (FS §10.2, §12.2)
        "1/2H": (27778, 236, 30, 106, 1353, 289, 3762, 3241, 103),   # printed pallets: 290 (anomaly, see README)
        "4/4": (41667, 284, 30, 110, 1389, 583, 6993, 6527, 207),
        "1/6": (13889, 195, 21, 76, 970, 107, 1925, 1198, 38),
        "THON": (9615, 81, 9, 52, 408, 75, 2853, 841, 27),
    }

    def test_consumption_per_million(self):
        for key, exp in self.EXPECTED.items():
            t = totals(run(key))
            got = tuple(int(t[c].total) for c in ("SHEETS", "N2", "SEAM_VARNISH", "POWDER", "CU_WIRE", "PALLET",
                                                   "PADS", "STRAP", "FILM"))
            self.assertEqual(got, exp, key)
            self.assertEqual(t["FRAME"].total, t["PALLET"].total)

    def test_order_of_250000_cans(self):
        r = run("4/4", 250_000)
        t = totals(r)
        self.assertEqual(r.summary["sheets"], 10417)
        self.assertAlmostEqual(float(r.summary["steel_kg"]["gross"]), 12034.5, delta=1)
        self.assertEqual((t["N2"].theoretical, t["CU_WIRE"].theoretical, t["POWDER"].theoretical,
                          t["SEAM_VARNISH"].theoretical), (D(71), D("347.25"), D("27.5"), D("7.5")))
        self.assertEqual((t["PALLET"].total, t["PADS"].total), (146, 1748))

    def test_rounding_modes(self):
        self.assertEqual(totals(run("THON"))["PALLET"].total, 75)
        self.assertEqual(totals(run("THON", mode="purchasing"))["PALLET"].total, 76)

    def test_joint_compound(self):
        self.assertEqual(totals(run("1/2H"))["JC"].total, 141)

    def test_tolerance_adds_sheets_not_theory(self):
        l = totals(run("1/2H", tau=8))["SHEETS"]
        self.assertAlmostEqual(float(l.theoretical), 27777.78, places=1)
        self.assertEqual(l.total, 30000)

    def test_deterministic(self):
        a, b = run("4/4", 250_000, "purchasing"), run("4/4", 250_000, "purchasing")
        self.assertEqual([(l.code, l.total) for l in a.bom_lines], [(l.code, l.total) for l in b.bom_lines])


class Geometry(SimpleTestCase):
    def test_flans_per_sheet(self):
        for key, n in (("1/2H", 36), ("4/4", 24), ("1/6", 72)):
            self.assertEqual(run(key).summary["n_geo"], n)
        self.assertEqual(run("THON").summary["n_geo"], 112)        # calibrated 104 drives the order
        self.assertEqual(run("THON").summary["pieces_per_sheet"], 104)

    def test_calibration_error_and_maximum_overlap(self):
        for key, n_geo in (("1/2H", 27), ("4/4", 16)):
            r = run(key, fmt=dataclasses.replace(P[key], w=D(10)))
            err = [w for w in r.warnings if w.code == "W-CAL-ERR"][0]
            self.assertEqual(err.data["n_geo"], n_geo)
        self.assertAlmostEqual(float(calibration.max_feasible_overlap(D(73), D(101), 36, D(952), D(926))), 8.66, places=2)
        for key, step in (("4/4", "2.9"), ("1/6", "3.3"), ("THON", "9.2")):
            f = P[key]
            self.assertEqual(str(calibration.floor_tenth(calibration.max_feasible_overlap(
                f.d, f.h, f.n_cal, f.sheet.W, f.sheet.L))), step)

    def test_loss_split_of_1_2h(self):
        loss = run("1/2H").nesting_geometry["body"]["loss"]
        self.assertEqual([round(float(loss[k]), 2) for k in ("net_pct", "seam_pct", "trim_pct")], [94.59, 3.30, 2.11])

    def test_calibration_flags(self):
        self.assertIn("W-CAL-OPP", [w.code for w in run("THON").warnings])

    def test_sheet_masses(self):
        got = [geometry.sheet_mass(P[k].sheet.t, P[k].sheet.W, P[k].sheet.L, D(7850)).quantize(D("0.0001")) for k in P]
        self.assertEqual(got[0], D("1.1072"))
        self.assertEqual(got[1], D("1.1553"))

    def test_hex_never_below_straight(self):
        rnd = random.Random(7)
        for _ in range(1500):
            W, L, Dm = D(rnd.randint(300, 1100)), D(rnd.randint(300, 1100)), D(rnd.randint(40, 150))
            self.assertGreaterEqual(nesting.best_count(W, L, Dm, D(0), "staggered"), nesting.best_count(W, L, Dm, D(0), "straight"))

    def test_drawing_equals_count(self):
        for W, L, Dm in ((828, 935, 99), (500, 300, 50), (870, 899, 73)):
            for layout in ("straight", "staggered"):
                self.assertEqual(len(nesting.circle_positions(D(W), D(L), D(Dm), D(2), layout)),
                                 nesting.best_count(D(W), D(L), D(Dm), D(2), layout))

    def test_end_layout_comparison(self):
        c = ends.layout_comparison(EndIn("Ø99", D(99), S("x", "0.20", "828", "935")), D(0), D(7850))
        self.assertEqual((c["n_straight"], c["n_hex"]), (72, 77))
        self.assertGreater(c["saving_pct"], 0)

    def test_nesting_contract(self):
        spec = PrintIn(seam_exclusion_mm=D(5), has_overprint=True)
        g = run("THON", print_spec=spec).nesting_geometry["body"]
        self.assertEqual(len(g["pieces"]), 104)
        self.assertEqual(len(g["comparison"]["geometric_only_pieces"]), 8)
        self.assertEqual(g["pieces"][0]["unprinted"], {"w": D(5)})
        self.assertEqual(g["pieces"][0]["overlap"], {"w": D("9.2")})


class Coating(SimpleTestCase):
    def kg(self, r):
        t = totals(r)
        return [round(float(t[c].theoretical + t[c].loss), 1) for c in ("COAT_INT_WHITE", "COAT_EXT_WHITE", "COAT_OVERPRINT")]

    def test_coating_covers_the_full_sheet(self):
        self.assertEqual(self.kg(run("1/2H")), [636.7, 538.7, 318.3])

    def test_other_presets(self):
        self.assertEqual(self.kg(run("4/4"))[0], 937.8)    # 0.865698 m² × 26 g/m² × 41 667 sheets
        self.assertEqual(self.kg(run("THON"))[0], 176.6)    # 0.706258 m² × 26 g/m² × 9 615 sheets

    def test_print_spec_lines(self):
        spec = PrintIn(ink_rate_g_m2=D(3), seam_exclusion_mm=D(5), has_overprint=False)
        t = totals(run("1/2H", print_spec=spec))
        self.assertNotIn("COAT_OVERPRINT", t)
        self.assertIn("INK", t)


class LineCheck(SimpleTestCase):
    def codes(self, r):
        return [w.code for w in r.warnings if w.code.startswith("W-LINE")]

    def test_the_press_receives_the_full_sheet(self):
        self.assertNotIn("W-LINE-MS-SHEET", self.codes(run("1/2H")))
        small = dataclasses.replace(P["1/2H"], sheet=S("small", "0.16", "400", "500"))
        with self.assertRaises(CalculationError):     # the flan no longer fits ... or the press range is exceeded first
            run("1/2H", fmt=dataclasses.replace(small, n_cal=None, d=D(600)))

    def test_hengli_range_uses_the_coil_width(self):
        wide = dataclasses.replace(P["1/2H"], sheet=SheetIn("w", D("0.16"), D("1190"), D("926")))
        self.assertNotIn("W-LINE-HL-SHEET", self.codes(run("1/2H", fmt=dataclasses.replace(wide, n_cal=None))))
        opt = OrderOptions(coil_trim_mm=D(20))        # 1190 + 20 > 1200
        self.assertIn("W-LINE-HL-SHEET", self.codes(run("1/2H", fmt=dataclasses.replace(wide, n_cal=None), options=opt)))

    def test_thon_fails_the_slitter(self):
        self.assertIn("W-LINE-SGS-BODY", self.codes(run("THON")))
        self.assertNotIn("W-LINE-SGS-BODY", self.codes(run("1/2H")))

    def test_supplier_confirmation_clears_warning(self):
        rates = dataclasses.replace(RATES, confirmations={"SGS120": "OK by supplier"})
        self.assertNotIn("W-LINE-SGS-BODY", self.codes(run("THON", rates=rates)))

    def test_machine_hours(self):          # FS §7.8, TC-26
        h = run("1/2H").summary["machine_hours"]
        self.assertEqual([round(float(h[k]), 2) for k in ("HL1200", "MS4", "SGS120")], [7.66, 3.27, 15.43])
        h = run("4/4", 250_000).summary["machine_hours"]
        self.assertEqual([round(float(h[k]), 2) for k in ("HL1200", "MS4", "SGS120")], [2.92, 1.23, 5.79])

    def test_bundle_supply_skips_the_hengli(self):
        r = run("1/2H", options=OrderOptions(supply_form="bundle"))
        self.assertNotIn("HL1200", r.summary["machine_hours"])
        self.assertNotIn("LIM-1", [c.check_code for c in r.line_checks])
        self.assertNotIn("HOURS_HL", totals(r))
        self.assertEqual(r.summary["supply_form"], "bundle")

    def test_order_profile_overrides_the_default(self):
        slow = ProfileIn(9, "SGS120", "Mesuré", strokes_per_min=D(75))
        h = run("1/2H", options=OrderOptions(profiles={"SGS120": slow})).summary
        self.assertEqual(round(float(h["machine_hours"]["SGS120"]), 2), 24.69)      # 75 strokes/min ÷ 4 columns = 18.75 sheets/min, no longer capped by 1800 sheets/h
        self.assertEqual(h["profiles"]["SGS120"]["label"], "Mesuré")

    def test_slowest_machine_limits_the_line(self):
        r = run("1/2H")
        self.assertEqual(r.summary["machine_hours"]["SGS120"] > r.summary["machine_hours"]["MS4"], True)
        self.assertIn("W-LINE-RATE", [w.code for w in r.warnings])
        lim5 = [c for c in r.line_checks if c.check_code == "LIM-5"][0]
        self.assertEqual(lim5.value["slowest"], "SGS120")

    def test_routing_order_is_enforced(self):
        bad = dataclasses.replace(P["1/2H"], routing=("coat", "coil_cut", "print", "flan_cut", "weld", "powder", "seam"))
        with self.assertRaises(CalculationError) as ctx:
            run("1/2H", fmt=bad)
        self.assertEqual(ctx.exception.code, "W-ORDER-SEQ")


class CoilSupply(SimpleTestCase):
    """FS §7.2: M_coil = M_sheets / (1 - sigma) · (W + m_w) / W, shown as one extra steel line."""

    def test_no_margin_no_scrap_warns_and_adds_nothing(self):
        r = run("1/2H")
        self.assertIn("W-COILSCRAP", [w.code for w in r.warnings])
        self.assertNotIn("STEEL_COIL", totals(r))

    def test_coil_margin_and_scrap(self):
        f = dataclasses.replace(P["1/2H"], sheet=dataclasses.replace(P["1/2H"].sheet, coil_trim_mm=D(10), coil_scrap_pct=D(2)))
        r = run("1/2H", fmt=f)
        gross = r.summary["steel_kg"]["gross"]
        expected = gross / D("0.98") * (D(952) + 10) / D(952)
        self.assertAlmostEqual(float(r.summary["steel_kg"]["coil"]), float(expected), places=3)
        self.assertAlmostEqual(float(totals(r)["STEEL_COIL"].total), float(r.summary["steel_kg"]["coil"] - gross), delta=1)   # kg lines are rounded
        self.assertEqual(r.summary["coil_width_mm"], D(962))
        self.assertNotIn("W-COILSCRAP", [w.code for w in r.warnings])

    def test_bundle_has_no_coil_line(self):
        f = dataclasses.replace(P["1/2H"], sheet=dataclasses.replace(P["1/2H"].sheet, coil_trim_mm=D(10), coil_scrap_pct=D(2)))
        r = run("1/2H", fmt=f, options=OrderOptions(supply_form="bundle"))
        self.assertNotIn("STEEL_COIL", totals(r))


class StampedEnds(SimpleTestCase):
    def stamped(self, coatings):
        f = P["1/2H"]
        return dataclasses.replace(f, bottom_end=dataclasses.replace(f.bottom_end, source="stamped", coatings=coatings))

    def test_bought_ends_have_no_varnish_line(self):
        self.assertFalse([c for c in totals(run("1/2H")) if c.startswith("END_VAR_")])

    def test_stamped_end_without_coating_warns(self):
        r = run("1/2H", fmt=self.stamped(()))
        self.assertIn("W-END-COATING", [w.code for w in r.warnings])

    def test_stamped_end_varnish_and_press_hours(self):
        r = run("1/2H", fmt=self.stamped(("COAT_INT_WHITE",)))
        lines = [c for c in totals(r) if c.startswith("END_VAR_B_")]
        self.assertEqual(lines, ["END_VAR_B_COAT_INT_WHITE"])
        self.assertGreater(r.summary["machine_hours"]["MS4"], run("1/2H").summary["machine_hours"]["MS4"])

    def test_order_can_switch_an_end_to_stamped(self):
        r = run("1/2H", options=OrderOptions(bottom_end_source="stamped"))
        self.assertEqual(r.summary["end_sources"], {"bottom_end": "stamped", "top_lid": "bought"})


class Approval(SimpleTestCase):
    def test_reasons(self):
        rates = dataclasses.replace(RATES, approval_threshold_pct=D(5))
        self.assertEqual(run("1/2H", tau=8, rates=rates).summary["approval_reasons"], ["tolerance", "scrap"])
        self.assertEqual(run("THON", tau=0, rates=dataclasses.replace(RATES, approval_threshold_pct=D(5))).summary["approval_reasons"], ["scrap"])
        self.assertFalse(run("1/2H", tau=8).summary["requires_approval"])      # no threshold -> never

    def test_prices_and_cost(self):
        rates = dataclasses.replace(RATES, unit_prices={"STEEL": D(100), "PALLET": D(10)})
        r = run("1/2H", rates=rates)
        self.assertIn("W-NOPRICE", [w.code for w in r.warnings])
        self.assertEqual(set(r.cost["by_family"]), {"steel", "packaging"})
