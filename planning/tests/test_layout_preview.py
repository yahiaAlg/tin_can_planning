"""Preview drawings: hexagonal cells for the staggered layout, square cells for the straight one, the two uncoated
soldering margins of every flan, and the responsive shell (hamburger menu)."""
import io
import json
import random
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase

from formats.models import CanFormat
from planning.engine import nesting


class CircleLayout(SimpleTestCase):
    def test_staggered_cells_are_pointy_top_hexagons_whose_width_is_the_pitch(self):
        pts, cell = nesting.circle_layout(D(870), D(899), D(73), D(0), "staggered")
        self.assertEqual(cell["shape"], "hexagon")
        self.assertEqual(cell["angle"], 0)
        self.assertAlmostEqual(float(cell["circumradius"]) * 3 ** 0.5, 73, places=6)        # flat-to-flat = pitch
        self.assertEqual(len(pts), nesting.best_count(D(870), D(899), D(73), D(0), "staggered"))
        row0 = [p for p in pts if p[1] == pts[0][1]]
        row1y = min(p[1] for p in pts if p[1] > pts[0][1])
        self.assertAlmostEqual(float(row1y - pts[0][1]), 73 * 3 ** 0.5 / 2, places=6)        # rows are sqrt(3)/2 pitch apart
        self.assertAlmostEqual(float(min(p[0] for p in pts if p[1] == row1y) - pts[0][0]), 36.5, places=6)   # odd rows shifted by half a pitch
        self.assertGreater(len(row0), 1)

    def test_straight_cells_are_squares_of_one_pitch(self):
        pts, cell = nesting.circle_layout(D(870), D(899), D(73), D(2), "straight")
        self.assertEqual(cell, {"shape": "square", "pitch": D(75)})
        self.assertEqual(len(pts), nesting.straight_count(D(870), D(899), D(73), D(2)))

    def test_transposed_sheet_gives_flat_top_hexagons(self):
        found = None
        for W in range(300, 700, 7):
            for L in range(700, 1100, 11):
                if nesting.hex_count(D(L), D(W), D(71), D(0)) > max(nesting.hex_count(D(W), D(L), D(71), D(0)),
                                                                    nesting.straight_count(D(W), D(L), D(71), D(0))):
                    found = (D(W), D(L))
                    break
            if found:
                break
        self.assertIsNotNone(found)
        pts, cell = nesting.circle_layout(found[0], found[1], D(71), D(0), "staggered")
        self.assertEqual((cell["shape"], cell["angle"]), ("hexagon", 30))
        x0 = pts[0][0]
        column = sorted(p[1] for p in pts if p[0] == x0)
        self.assertAlmostEqual(float(column[1] - column[0]), 71.0, places=6)  # same column: one pitch apart along y
        self.assertEqual(len(pts), nesting.best_count(found[0], found[1], D(71), D(0), "staggered"))

    def test_points_match_the_engine_count_and_stay_inside_the_sheet(self):
        rnd = random.Random(7)
        for _ in range(300):
            W, L, Dm = (D(rnd.randint(300, 1200)), D(rnd.randint(300, 1200)), D(rnd.randint(30, 120)))
            s = D(rnd.choice([0, 2, 4]))
            for layout in ("straight", "staggered"):
                pts, _ = nesting.circle_layout(W, L, Dm, s, layout)
                self.assertEqual(len(pts), nesting.best_count(W, L, Dm, s, layout))
                r = Dm / 2 - D("0.001")
                self.assertTrue(all(r <= x <= W - r and r <= y <= L - r for x, y in pts))

    def test_circle_positions_is_unchanged_for_callers(self):
        self.assertEqual(nesting.circle_positions(D(870), D(899), D(73), D(0), "staggered"),
                         nesting.circle_layout(D(870), D(899), D(73), D(0), "staggered")[0])


class PreviewPayload(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        u = User.objects.create_user("planner", password="pw")
        u.profile.role = "planner"
        u.profile.save()
        cls.fmt = CanFormat.objects.filter(status="released").first()

    def preview(self, layout):
        c = Client()
        c.force_login(User.objects.get(username="planner"))
        body = {"format": self.fmt.pk, "quantity": 1000000, "tolerance_pct": 0, "layout": layout, "rounding_mode": "calibration"}
        r = c.post("/api/calc/preview/", json.dumps(body), content_type="application/json")
        self.assertEqual(r.status_code, 200, r.content[:300])
        return r.json()["nesting"]

    def test_body_carries_the_two_uncoated_margins(self):
        body = self.preview("straight")["body"]
        w = float(self.fmt.seam_overlap_mm)
        self.assertEqual(float(body["seam_margin"]["total"]), w)
        self.assertEqual(float(body["seam_margin"]["each"]), w / 2)
        self.assertEqual(body["seam_margin"]["sides"], 2)
        self.assertIn("w", body["flan"])

    def test_quinconce_ends_are_hexagonal_and_droite_ends_square(self):
        hexa, straight = self.preview("staggered"), self.preview("straight")
        for part in ("bottom_end", "top_lid"):
            self.assertEqual(hexa[part]["cell"]["shape"], "hexagon", part)
            self.assertIn("circumradius", hexa[part]["cell"])
            self.assertEqual(straight[part]["cell"]["shape"], "square", part)
            self.assertIn("reference", hexa[part])

    def test_positions_not_used_by_the_calibrated_count_are_sent_as_spare(self):
        g = self.preview("staggered")["bottom_end"]
        used, spare = len(g["pieces"]), len(g["spare"])
        self.assertGreater(used, 0)
        pts, _ = nesting.circle_layout(D(g["sheet"]["W"]), D(g["sheet"]["L"]), D(g["diameter"]), D(0), "staggered")
        self.assertEqual(used + spare, len(pts))


class ResponsiveShell(TestCase):
    @classmethod
    def setUpTestData(cls):
        u = User.objects.create_user("viewer", password="pw")
        u.profile.role = "viewer"
        u.profile.save()

    def page(self):
        c = Client()
        c.force_login(User.objects.get(username="viewer"))
        return c.get("/").content.decode()

    def test_hamburger_button_drawer_and_backdrop_are_wired(self):
        html = self.page()
        self.assertIn('id="nav-toggle"', html)
        self.assertIn('aria-controls="sidebar"', html)
        self.assertIn('aria-expanded="false"', html)
        self.assertIn('<nav class="sidebar" id="sidebar"', html)
        self.assertIn('id="nav-backdrop"', html)
        self.assertIn('id="nav-close"', html)
        self.assertIn("viewport", html)

    def test_stylesheet_is_mobile_first_with_an_off_canvas_sidebar(self):
        import pathlib
        css = (pathlib.Path(__file__).resolve().parents[2] / "static/css/app.css").read_text()
        self.assertIn("transform:translateX(-100%)", css)
        self.assertIn("body.nav-open .sidebar", css)
        self.assertIn("@media(min-width:992px)", css)
        self.assertNotIn(".sidebar{display:none}", css)
