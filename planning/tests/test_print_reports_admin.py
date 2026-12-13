"""Step 6 pages rendered for real, per role: print (Mise au Mille and purchasing variant), the six reports,
core settings / company / audit and the user pages."""
import html
import io
import json
import re
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, SimpleTestCase, TestCase

from catalog.models import MaterialRate
from core.models import AuditLog, SystemSetting
from formats.models import CanFormat
from planning import printing, services
from planning.models import ProductionOrder

ROLES = ("admin", "methods", "planner", "purchasing", "manager", "viewer")


def flat(text):
    """Page text with the French narrow / no-break spaces turned into plain spaces."""
    return text.replace("\u202f", " ").replace("\xa0", " ")


class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ROLES:
            u = User.objects.create_user(role, password="pw", email=f"{role}@x.dz")
            u.profile.role = role
            u.profile.save()
        cls.fmt = CanFormat.objects.get(code="1/2H OF", status="released")

    def get(self, role, path):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c.get(path)

    def order(self, calculate=True, **kw):
        o = ProductionOrder.objects.create(can_format=self.fmt, quantity=kw.pop("quantity", 1_000_000),
                                           created_by=User.objects.get(username="planner"), **kw)
        if calculate:
            services.calculate_order(o)
            o.refresh_from_db()
        return o

    def price(self, code="STEEL", value="1.5"):
        rate = MaterialRate.objects.get(code=code, status="active")
        rate.unit_price = D(value)
        rate.save()


class PrintPages(Base):
    def test_mise_au_mille_grid_and_figures(self):
        o = self.order()
        r = self.get("planner", f"/orders/{o.pk}/print/")
        self.assertEqual(r.status_code, 200)
        t = flat(r.content.decode())
        for text in ("Mise au Mille de consommation de matières premières", "Pour produire 1 000 000 boîtes 1/2H OF dia 73 x 101",
                     "Nombre de feuilles (952×926×0,16)", "1/36", "Azote liquide", "0,000236", "Plans de découpe",
                     "Bureau des Méthodes", o.reference):
            self.assertIn(text, t)
        self.assertNotIn("Théorique", t)
        self.assertNotIn("sidebar", t)                       # standalone page: never extends base.html
        self.assertNotIn("bootstrap", t)
        self.assertEqual(t.count("<svg"), 4)                 # three sheet drawings + legend
        self.assertNotIn("<script", t)                       # no JavaScript beyond the print button

    def test_standard_print_never_carries_prices(self):
        self.price()
        o = self.order()
        t = self.get("purchasing", f"/orders/{o.pk}/print/").content.decode()
        self.assertNotIn("Prix unitaire", t)
        self.assertNotIn("DA", t.replace("DÉCOUPE", ""))     # no currency amount on the Mise au Mille

    def test_purchasing_variant_columns_and_price_omission_per_role(self):
        self.price()
        o = self.order()
        url = f"/orders/{o.pk}/print/?variant=purchasing"
        seen = {}
        for role in ("admin", "purchasing", "manager", "planner", "viewer"):
            r = self.get(role, url)
            code = r.status_code
            seen[role] = r.content.decode() if code == 200 else code
        for role in ("admin", "purchasing", "manager", "planner"):
            self.assertIn("Théorique", seen[role], role)
        self.assertIn("Prix unitaire", seen["admin"])
        self.assertIn("Prix unitaire", seen["purchasing"])
        self.assertIn("Montant", seen["admin"])
        self.assertNotIn("Prix unitaire", seen["manager"])   # manager sees amounts, never unit prices
        self.assertIn("Montant", seen["manager"])
        self.assertIn("Coût total", seen["manager"])
        self.assertNotIn("Prix unitaire", seen["planner"])
        self.assertNotIn("Montant", seen["planner"])
        self.assertNotIn("Coût total", seen["planner"])
        self.assertIn(seen["viewer"], (403, 302))            # viewer has no export capability

    def test_purchasing_variant_shows_steel_detail_and_losses(self):
        o = self.order()
        t = self.get("purchasing", f"/orders/{o.pk}/print/?variant=purchasing").content.decode()
        self.assertIn("surface nette du cylindre", t)
        self.assertIn("Perte d'acier par pièce", t)
        self.assertIn("Corps", t)

    def test_estimated_rates_are_marked(self):
        o = self.order()
        line = o.bom_lines.get(code="N2")
        line.trail = {**line.trail, "source": "estimated"}
        line.save()
        t = self.get("planner", f"/orders/{o.pk}/print/").content.decode()
        self.assertIn("(est. ± 10 %)", t)
        self.assertIn("valeur estimée", t)

    def test_footer_states_mode_tolerance_and_rate_versions(self):
        o = self.order(scrap_tolerance_pct=D("2"))
        t = self.get("planner", f"/orders/{o.pk}/print/").content.decode()
        self.assertIn("Tolérance : 2 %", t)
        self.assertIn("Étalonnage", t)
        self.assertIn("en vigueur du 26/10/2025", t)
        self.assertNotIn("1/36", t)                          # with a tolerance the ratio is a decimal

    def test_uncalculated_order_redirects_and_export_is_audited(self):
        draft = self.order(calculate=False)
        self.assertEqual(self.get("planner", f"/orders/{draft.pk}/print/").status_code, 302)
        o = self.order()
        self.get("planner", f"/orders/{o.pk}/print/")
        self.get("planner", f"/orders/{o.pk}/print/?variant=purchasing")
        variants = [a.detail_json.get("variant") for a in AuditLog.objects.filter(action_type="export")]
        self.assertEqual(sorted(variants), ["mise-au-mille", "purchasing"])

    def test_order_page_links_both_prints(self):
        o = self.order()
        t = self.get("planner", f"/orders/{o.pk}/").content.decode()
        self.assertIn("variant=purchasing", t)


class PrintingHelpers(SimpleTestCase):
    GEO = {"sheet": {"W": "100", "L": "80", "t": "0.2"},
           "pieces": [{"id": 1, "x": "0", "y": "0", "w": "40", "h": "30", "rotated": False, "overlap": {"w": "5"},
                       "unprinted": {"w": "3"}}]}

    def test_sheet_svg_draws_stored_coordinates_only(self):
        svg = str(printing.sheet_svg(self.GEO, "t"))
        self.assertIn('viewBox="-7.00 -7.00 114.00 94.00"', svg)
        self.assertIn("M0.00 0.00h40.00v30.00h-40.00z", svg)
        self.assertIn("M35.00 0.00h5.00v30.00h-5.00z", svg)          # seam stripe
        self.assertNotIn("#0f766e", svg)                             # grayscale: no teal on paper

    def test_circles_get_a_skeleton_zone(self):
        geo = {"sheet": {"W": "100", "L": "80", "t": "0.2"}, "pieces": [{"id": 1, "cx": "20", "cy": "20", "r": "10"}]}
        svg = str(printing.sheet_svg(geo, "c"))
        self.assertIn("url(#c-skel)", svg)
        self.assertIn("a10.00 10.00", svg)


class ReportPages(Base):
    NAMES = ("scrap-breakdown", "layout-comparison", "consumption", "cost-summary", "rate-history", "line-check")

    def test_every_report_renders_empty_and_filled_for_allowed_roles(self):
        for filled in (False, True):
            if filled:
                self.price()
                self.order()
            for name in self.NAMES:
                for role in ROLES:
                    r = self.get(role, f"/reports/{name}/")
                    want = 200 if role != "viewer" or name != "cost-summary" else 403
                    if name == "cost-summary" and role in ("methods", "planner", "viewer"):
                        want = 403
                    self.assertEqual(r.status_code, want, (name, role, filled))

    def test_cost_summary_is_restricted_to_cost_roles(self):
        for role in ("admin", "purchasing", "manager"):
            self.assertEqual(self.get(role, "/reports/cost-summary/").status_code, 200)
        for role in ("planner", "methods", "viewer"):
            self.assertEqual(self.get(role, "/reports/cost-summary/").status_code, 403)
        links = self.get("planner", "/reports/scrap-breakdown/").content.decode()
        self.assertNotIn("/reports/cost-summary/", links.split('aria-label="Rapports"')[1].split("</ul>")[0])

    def test_empty_states(self):
        self.assertContains(self.get("admin", "/reports/scrap-breakdown/"), "Aucune chute à analyser")
        self.assertContains(self.get("admin", "/reports/cost-summary/"), "Aucun ordre chiffré")
        self.assertContains(self.get("admin", "/reports/line-check/"), "Aucun contrôle de ligne")

    def test_scrap_report_table_charts_and_filter(self):
        self.order()
        r = self.get("planner", "/reports/scrap-breakdown/")
        self.assertContains(r, "steelChart")
        self.assertContains(r, "Détail par pièce")
        self.assertContains(r, "Couvercle")
        data = json.loads(re.search(r'id="report-data" type="application/json">(.*?)</script>', r.content.decode(), re.S).group(1))
        self.assertEqual(data[0]["format"], "1/2H OF")
        self.assertEqual(len(self.get("planner", "/reports/scrap-breakdown/?fmt=4/4 ON").context["rows"]), 0)
        self.assertEqual(len(self.get("planner", "/reports/scrap-breakdown/?fmt=1/2H OF").context["rows"]), 3)

    def test_scrap_chart_uses_threshold_from_settings(self):
        self.order()
        SystemSetting.objects.create(key="approval_threshold_pct", value="7")
        self.assertContains(self.get("planner", "/reports/scrap-breakdown/"), "Seuil 7,00")

    def test_layout_comparison_lists_every_end(self):
        r = self.get("planner", "/reports/layout-comparison/")
        self.assertContains(r, "Couvercle EOE Ø52")
        self.assertContains(r, "piecesChart")
        self.assertContains(r, "Quinconce")

    def test_consumption_filters(self):
        self.assertContains(self.get("planner", "/reports/consumption/"), "Azote liquide")
        only = self.get("planner", "/reports/consumption/?fmt=4/4 ON").context["rows"]
        self.assertTrue(only and {r["format"] for r in only} == {"4/4 ON"})
        self.assertEqual(len(self.get("planner", "/reports/consumption/?source=estimated").context["rows"]), 0)

    def test_cost_summary_family_chart_and_totals(self):
        for code in ("STEEL", "N2", "PALLET"):
            self.price(code, "2")
        o = self.order()
        r = self.get("manager", "/reports/cost-summary/")
        self.assertContains(r, o.reference)
        self.assertContains(r, "costChart")
        self.assertIn("steel", r.context["rows"][0]["family_per_1000"])

    def test_rate_history_hides_unit_prices_from_other_roles(self):
        self.price("STEEL", "1234.5")
        for role, shown in (("admin", True), ("purchasing", True), ("planner", False), ("manager", False)):
            t = flat(self.get(role, "/reports/rate-history/").content.decode())
            self.assertEqual("1 234,50" in t, shown, role)
        t = self.get("planner", "/reports/rate-history/?category=coating&status=active").content.decode()
        self.assertIn("COAT_INT_WHITE", t)
        self.assertNotIn("PALLET", t)

    def test_rate_history_lists_orders_using_a_version(self):
        o = self.order()
        o.status = "issued"
        ProductionOrder.objects.filter(pk=o.pk).update(status="issued")
        self.assertContains(self.get("planner", "/reports/rate-history/"), o.reference)

    def test_line_check_report(self):
        o = self.order()
        r = self.get("planner", "/reports/line-check/")
        self.assertContains(r, o.reference)
        self.assertContains(r, "Avertissement")
        self.assertContains(r, "hoursChart")
        self.assertContains(r, "Petit côté de la pièce")
        only = self.get("planner", "/reports/line-check/?machine=MS4").context["rows"]
        self.assertTrue(only and all(x["machine"] == "MS4" for x in only))
        self.assertEqual(len(self.get("planner", "/reports/line-check/?result=info").context["rows"]), 1)

    def test_unknown_report_is_404_and_api_accepts_filters(self):
        self.assertEqual(self.get("admin", "/reports/nope/").status_code, 404)
        self.order()
        data = self.get("admin", "/api/reports/scrap-breakdown/?fmt=1/2H OF").json()
        self.assertEqual({r["format"] for r in data["rows"]}, {"1/2H OF"})

    def test_no_english_chrome_on_report_pages(self):
        self.order()
        for name in self.NAMES:
            t = self.get("admin", f"/reports/{name}/").content.decode()
            for word in ("Filter", "Reset", "Apply", "No data", "Total cost"):
                self.assertNotIn(f">{word}<", t, (name, word))


class CorePages(Base):
    def test_settings_company_users_for_admin_only_audit_for_audit_roles(self):
        for path in ("/settings/", "/settings/company/", "/accounts/users/", "/accounts/users/new/"):
            for role in ROLES:
                self.assertEqual(self.get(role, path).status_code, 200 if role == "admin" else 403, (path, role))
        for role in ROLES:
            want = 200 if role in ("admin", "manager") else 403
            self.assertEqual(self.get(role, "/audit/").status_code, want, role)

    def test_settings_form_saves_and_clears(self):
        c = Client()
        c.force_login(User.objects.get(username="admin"))
        page = html.unescape(c.get("/settings/").content.decode())
        for text in ("Masse volumique de l'acier", "Seuil d'approbation", "Société"):
            self.assertIn(text, page)
        data = {"steel_density_kg_m3": "7850", "approval_threshold_pct": "6", "strap_m_per_pallet": "11.2",
                "film_g_per_pallet": "355", "default_scrap_tolerance_pct": "", "default_rounding_mode": ""}
        self.assertEqual(c.post("/settings/", data).status_code, 302)
        self.assertEqual(SystemSetting.get_decimal("approval_threshold_pct"), D("6"))
        c.post("/settings/", {**data, "approval_threshold_pct": ""})
        self.assertIsNone(SystemSetting.get_decimal("approval_threshold_pct"))

    def test_company_form_in_french(self):
        c = Client()
        c.force_login(User.objects.get(username="admin"))
        t = c.get("/settings/company/").content.decode()
        for label in ("Ville", "NIF", "Service", "Banque"):
            self.assertIn(label, t)
        self.assertIn('enctype="multipart/form-data"', t)
        r = c.post("/settings/company/", {"name": "K-PLAST", "department_name": "Bureau des Méthodes", "city": "Sétif",
                                          "country": "Algérie", "tva_rate": "19.00", "currency": "DZD"})
        self.assertEqual(r.status_code, 302)
        o = self.order()
        self.assertContains(self.get("planner", f"/orders/{o.pk}/print/"), "Sétif")

    def test_audit_log_filters_and_french_actions(self):
        o = self.order()
        self.get("planner", f"/orders/{o.pk}/print/")
        r = self.get("manager", "/audit/")
        self.assertContains(r, "Journal d'audit")
        self.assertContains(r, "Calcul")
        self.assertContains(r, "Export")
        only = self.get("manager", "/audit/?action_type=export")
        self.assertContains(only, o.reference)
        self.assertEqual({e.action_type for e in only.context["page"].object_list}, {"export"})
        self.assertContains(self.get("manager", "/audit/?user=nobody"), "Aucune entrée")
        self.assertNotContains(r, "Update</span>")

    def test_user_list_form_and_password_pages(self):
        t = self.get("admin", "/accounts/users/").content.decode()
        for role in ("Planificateur", "Achats", "Direction", "Consultation"):
            self.assertIn(role, t)
        self.assertIn("Nouvel utilisateur", t)
        planner = User.objects.get(username="planner")
        edit = self.get("admin", f"/accounts/users/{planner.pk}/").content.decode()
        self.assertIn("planner", edit)
        self.assertIn("Rôle", edit)
        self.assertNotIn("Administrator", edit)
        self.assertIn("Planificateur", edit)
        pw = self.get("admin", f"/accounts/users/{planner.pk}/password/").content.decode()
        self.assertIn("Nouveau mot de passe", pw)
        self.assertIn("Changer le mot de passe", pw)

    def test_user_create_edit_deactivate_and_password_change(self):
        c = Client()
        c.force_login(User.objects.get(username="admin"))
        r = c.post("/accounts/users/new/", {"username": "nadia", "first_name": "Nadia", "last_name": "B", "email": "n@x.dz",
                                   "role": "planner", "password1": "Zx-98765-qq", "password2": "Zx-98765-qq"})
        self.assertEqual(r.status_code, 302)
        u = User.objects.get(username="nadia")
        self.assertEqual(u.profile.role, "planner")
        c.post(f"/accounts/users/{u.pk}/", {"first_name": "Nadia", "last_name": "B", "email": "n@x.dz", "role": "viewer"})
        u.profile.refresh_from_db()
        self.assertEqual((u.profile.role, u.profile.is_active), ("viewer", False))
        self.assertContains(c.get("/accounts/users/"), "Désactivé")
        self.assertEqual(c.post(f"/accounts/users/{u.pk}/password/", {"new_password1": "Ab-12345-zz", "new_password2": "Ab-12345-zz"}).status_code, 302)
        u.refresh_from_db()
        self.assertTrue(u.check_password("Ab-12345-zz"))
        bad = c.post("/accounts/users/new/", {"username": "x", "role": "viewer", "password1": "a", "password2": "b"})
        self.assertEqual(bad.status_code, 200)
        self.assertFalse(User.objects.filter(username="x").exists())


class MessageCatalogue(SimpleTestCase):
    def test_french_and_english(self):
        from django.utils import translation

        from core.i18n import FR, tr
        with translation.override("fr"):
            self.assertEqual(tr("Sheet created."), "Feuille créée.")
            self.assertEqual(tr("OF-2026-0001 cancelled."), "OF-2026-0001 annulé.")
            self.assertEqual(tr("Decision recorded: approved."), "Décision enregistrée : approuvée.")
            self.assertEqual(tr("PSF code X1 already exists."), "Le code PSF X1 existe déjà.")
            self.assertEqual(tr("Texte déjà français."), "Texte déjà français.")
            self.assertTrue(all(isinstance(v, str) and v for v in FR.values()))
        with translation.override("en"):
            self.assertEqual(tr("Sheet created."), "Sheet created.")
            self.assertEqual(tr("{ref} cancelled.", ref="OF-1"), "OF-1 cancelled.")


class MessagesRendered(Base):
    def test_toast_is_french_by_default(self):
        c = Client()
        c.force_login(User.objects.get(username="planner"))
        o = self.order(calculate=False)
        r = c.post(f"/orders/{o.pk}/cancel/", {"reason": ""}, follow=True)
        text = html.unescape(r.content.decode())
        self.assertNotIn("cancelled.", text)
        self.assertIn("annulé", text)

    def test_blocking_error_toast_is_french(self):
        c = Client()
        c.force_login(User.objects.get(username="planner"))
        o = self.order(calculate=False)
        r = c.post(f"/orders/{o.pk}/issue/", follow=True)
        text = html.unescape(r.content.decode())
        self.assertNotIn("Only calculated or approved orders can be issued.", text)
        self.assertIn("Seul un ordre calculé ou approuvé peut être émis.", text)
