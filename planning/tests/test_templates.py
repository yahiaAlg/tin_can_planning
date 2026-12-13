"""Real template rendering (no stubbed render): base shell, partials, filters, error pages."""
import io
from decimal import Decimal as D

from django.contrib.auth.models import User
from django.core.management import call_command
from django.template import Context, Template
from django.test import Client, SimpleTestCase, TestCase


class FilterTests(SimpleTestCase):
    def render(self, tpl, **ctx):
        return Template("{% load planning_filters %}" + tpl).render(Context(ctx))

    def test_number_formatting_uses_french_separators_on_decimal(self):
        out = self.render("{{ v|qty:'kg' }}|{{ w|qty:'pcs' }}|{{ p|pct2 }}|{{ h|hours }}", v=D("623.25"), w=D("1000000"),
                          p=D("94.5933"), h=D("15.4321"))
        kg, pcs, pct, hrs = out.split("|")
        self.assertEqual(kg, "623,3")
        self.assertEqual(pcs, "1\u202f000\u202f000")
        self.assertEqual(pct, "94,59\u202f%")
        self.assertEqual(hrs, "15,43\u202fh")

    def test_missing_values_are_dashes_never_zero(self):
        self.assertEqual(self.render("{{ v|qty:'kg' }}{{ p|pct2 }}{{ a|da_format }}", v=None, p="", a=None), "———")

    def test_status_badge_has_icon_label_and_class(self):
        out = self.render("{% status_badge 'order' 'pending_approval' %}")
        self.assertIn("badge-approbation", out)
        self.assertIn("bi-hourglass-split", out)
        self.assertIn("En approbation", out)

    def test_french_choice_labels(self):
        self.assertEqual(self.render("{{ x|fr }}", x="Staggered (hexagonal)"), "Quinconce (hexagonale)")


class ShellTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ("admin", "viewer", "manager", "planner"):
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()

    def get(self, role, path):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c.get(path)

    def test_login_page(self):
        r = Client().get("/accounts/login/")
        self.assertContains(r, "Se connecter")
        self.assertContains(r, "csrfmiddlewaretoken")

    def test_dashboard_for_each_role_and_navigation_by_capability(self):
        admin = self.get("admin", "/")
        self.assertContains(admin, "Tableau de bord")
        self.assertContains(admin, "Paramètres")
        self.assertContains(admin, "Journal d'audit")
        viewer = self.get("viewer", "/")
        self.assertNotContains(viewer, "Paramètres")
        self.assertNotContains(viewer, "Approbations")
        self.assertNotContains(viewer, "Coûts")
        manager = self.get("manager", "/")
        self.assertContains(manager, "Approbations")
        self.assertContains(manager, "Coûts")
        self.assertNotContains(manager, "Paramètres")

    def test_new_order_button_only_for_planners(self):
        self.assertContains(self.get("planner", "/"), "Nouvel ordre")
        self.assertNotContains(self.get("viewer", "/"), "Nouvel ordre")

    def test_company_in_sidebar_and_language_switch(self):
        r = self.get("admin", "/")
        self.assertContains(r, "K-PLAST")
        self.assertContains(r, "/i18n/set-language/")

    def test_error_pages(self):
        r = self.get("viewer", "/sheets/new/")
        self.assertContains(r, "Accès refusé", status_code=403)
        self.assertContains(self.get("viewer", "/does-not-exist/"), "Page introuvable", status_code=404)

    def test_dashboard_with_orders_embeds_chart_data(self):
        from formats.models import CanFormat
        from planning import services
        from planning.models import ProductionOrder
        o = ProductionOrder.objects.create(can_format=CanFormat.objects.get(code="1/2H OF"), quantity=100000)
        services.calculate_order(o)
        ProductionOrder.objects.filter(pk=o.pk).update(status="issued", issued_at="2026-01-01T00:00:00Z")
        r = self.get("admin", "/")
        self.assertContains(r, 'id="steel-data"')
        self.assertContains(r, "1/2H OF")
