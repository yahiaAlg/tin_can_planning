"""Value lists (« Listes de valeurs »): defaults, CRUD, permissions, protection of used / system values, quick-add API,
and the selects that read them (PSF builder, sheet, end, rate forms)."""
import io
import json

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase

from catalog import references as refs
from catalog.models import PSFCode, ReferenceValue, SteelSheet


class ListsBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ("admin", "methods", "planner", "purchasing", "viewer"):
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()

    def client_as(self, role):
        c = Client()
        c.force_login(User.objects.get(username=role))
        return c

    def rv(self, key, code, parent=None):
        qs = ReferenceValue.objects.filter(list_key=key, code=code)
        if parent:
            qs = qs.filter(parent__code=parent)
        return qs.get()


class Defaults(ListsBase):
    def test_workbook_values_are_seeded(self):
        self.assertEqual(refs.codes("psf_family"), {"D", "V", "I"})
        self.assertEqual(refs.codes("psf_cut", parent_code="1"), {"01", "02", "03", "04"})
        self.assertIn("41", refs.codes("psf_cut", parent_code="2"))          # EOE Ø65
        self.assertEqual(refs.codes("psf_phase", parent_code="V"), {"1", "2", "3"})
        self.assertEqual(refs.codes("psf_execution", parent_code="D"), {"1", "2"})
        self.assertEqual(refs.nature_digit("tinplate"), "1")
        self.assertEqual(refs.nature_code("2"), "eccs")

    def test_seeding_is_idempotent_and_keeps_edits(self):
        v = self.rv("psf_family", "D")
        v.label = "Découpe (modifiée)"
        v.save()
        before = ReferenceValue.objects.count()
        call_command("seed_initial_data", stdout=io.StringIO())
        self.assertEqual(ReferenceValue.objects.count(), before)
        self.assertEqual(refs.label("psf_family", "D"), "Découpe (modifiée)")

    def test_label_is_language_aware_and_falls_back_to_the_code(self):
        from django.utils import translation
        with translation.override("en"):
            self.assertEqual(refs.label("psf_family", "D"), "Cutting")
        self.assertEqual(refs.label("psf_family", "D"), "Découpe")
        self.assertEqual(refs.label("psf_family", "Z"), "Z")


class Crud(ListsBase):
    def test_index_and_list_pages_render_for_every_role(self):
        for role in ("admin", "viewer"):
            c = self.client_as(role)
            self.assertContains(c.get("/lists/"), "Codes de coupe PSF")
            for key in refs.LISTS:
                self.assertEqual(c.get(f"/lists/{key}/").status_code, 200, key)

    def test_create_edit_archive_delete_cycle(self):
        c = self.client_as("methods")
        r = c.post("/lists/psf_cut/new/", {"code": "05", "label": "3 pièces Ø80 mm", "parent": self.rv("psf_ref_type", "1").pk,
                                          "group": "Flan", "sort_order": 5, "is_active": "on"})
        self.assertEqual(r.status_code, 302)
        new = self.rv("psf_cut", "05")
        self.assertIn("05", refs.codes("psf_cut", parent_code="1"))
        c.post(f"/lists/psf_cut/{new.pk}/", {"code": "05", "label": "3 pièces Ø81 mm", "parent": new.parent_id, "group": "Flan",
                                             "sort_order": 5, "is_active": "on"})
        new.refresh_from_db()
        self.assertEqual(new.label, "3 pièces Ø81 mm")
        c.post(f"/lists/psf_cut/{new.pk}/toggle/")
        self.assertNotIn("05", refs.codes("psf_cut", parent_code="1"))          # archived: gone from the selects
        c.post(f"/lists/psf_cut/{new.pk}/delete/")
        self.assertFalse(ReferenceValue.objects.filter(pk=new.pk).exists())

    def test_code_rules_and_duplicates(self):
        c = self.client_as("admin")
        parent = self.rv("psf_ref_type", "1").pk
        bad = c.post("/lists/psf_cut/new/", {"code": "5", "label": "x", "parent": parent, "sort_order": 0, "is_active": "on"})
        self.assertContains(bad, "Deux chiffres")
        dup = c.post("/lists/psf_cut/new/", {"code": "01", "label": "x", "parent": parent, "sort_order": 0, "is_active": "on"})
        self.assertEqual(dup.status_code, 200)
        self.assertEqual(ReferenceValue.objects.filter(list_key="psf_cut", code="01").count(), 1)
        noparent = c.post("/lists/psf_phase/new/", {"code": "4", "label": "x", "sort_order": 0, "is_active": "on"})
        self.assertEqual(noparent.status_code, 200)
        self.assertFalse(ReferenceValue.objects.filter(list_key="psf_phase", code="4").exists())

    def test_permissions_per_list(self):
        data = {"code": "X", "label": "Autre", "sort_order": 0, "is_active": "on"}
        self.assertEqual(self.client_as("viewer").post("/lists/psf_family/new/", data).status_code, 403)
        self.assertEqual(self.client_as("planner").post("/lists/psf_family/new/", data).status_code, 403)
        self.assertEqual(self.client_as("purchasing").post("/lists/psf_family/new/", data).status_code, 403)
        # the purchasing role keeps the currency list (it enters the prices)
        eur = {"code": "GBP", "label": "GBP — Livre", "extra": "£", "sort_order": 0, "is_active": "on"}
        self.assertEqual(self.client_as("purchasing").post("/lists/currency/new/", eur).status_code, 302)
        self.assertEqual(refs.extra("currency", "GBP"), "£")
        self.assertContains(self.client_as("viewer").get("/lists/psf_family/"), "Votre rôle peut consulter")
        self.assertNotContains(self.client_as("viewer").get("/lists/psf_family/"), "Nouvelle valeur")

    def test_used_value_keeps_its_code_and_cannot_be_deleted(self):
        fam = self.rv("psf_family", "D")
        c = self.client_as("admin")
        self.assertGreaterEqual(fam.usage_count(), 1)                          # the seeded PSF codes use it
        c.post(f"/lists/psf_family/{fam.pk}/delete/")
        self.assertTrue(ReferenceValue.objects.filter(pk=fam.pk).exists())
        c.post(f"/lists/psf_family/{fam.pk}/", {"code": "Z", "label": "Découpe", "sort_order": 1, "is_active": "on"})
        fam.refresh_from_db()
        self.assertEqual(fam.code, "D")                                       # the code field is locked once used

    def test_system_values_cannot_be_archived_or_deleted(self):
        coating = self.rv("rate_category", "coating")
        c = self.client_as("methods")
        c.post(f"/lists/rate_category/{coating.pk}/toggle/")
        c.post(f"/lists/rate_category/{coating.pk}/delete/")
        coating.refresh_from_db()
        self.assertTrue(coating.is_active)
        self.assertContains(c.get("/lists/rate_category/"), "Système")

    def test_parent_with_children_cannot_be_deleted(self):
        c = self.client_as("admin")
        d = self.rv("psf_family", "I")
        c.post(f"/lists/psf_family/{d.pk}/delete/")
        self.assertTrue(ReferenceValue.objects.filter(pk=d.pk).exists())     # its phases and executions depend on it


class QuickAddApi(ListsBase):
    def post(self, role, key, body):
        return self.client_as(role).post(f"/api/lists/{key}/", json.dumps(body), content_type="application/json")

    def test_adds_a_child_value_from_the_parent_code(self):
        r = self.post("methods", "psf_phase", {"code": "4", "label": "Vernis 4ᵉ couche", "parent_code": "V"})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["parent"], "V")
        self.assertIn("4", refs.codes("psf_phase", parent_code="V"))
        self.assertNotIn("4", refs.codes("psf_phase", parent_code="D"))

    def test_errors_are_returned_as_json(self):
        r = self.post("methods", "psf_family", {"code": "ab", "label": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("error", r.json())
        self.assertEqual(self.post("viewer", "psf_family", {"code": "Z", "label": "x"}).status_code, 403)
        self.assertEqual(Client().post("/api/lists/psf_family/", "{}", content_type="application/json").status_code, 401)

    def test_new_value_shows_up_in_the_selects(self):
        self.post("methods", "psf_execution", {"code": "3", "label": "Coupe hexagonale", "parent_code": "D"})
        html = self.client_as("methods").get("/psf/new/").content.decode()
        self.assertIn("Coupe hexagonale", html)


class SelectsReadTheLists(ListsBase):
    def test_psf_builder_has_only_selects_for_its_segments(self):
        html = self.client_as("methods").get("/psf/new/").content.decode()
        for name in ("family", "sheet", "nature", "ref_type", "cut_code", "phase", "execution"):
            self.assertRegex(html, rf'<select[^>]*name="{name}"', name)
        for name in ("cut_code", "phase", "execution"):
            self.assertNotRegex(html, rf'<input[^>]*name="{name}"')
        self.assertIn('data-depends="id_family"', html)
        self.assertIn('data-parent="V"', html)                                # phases carry their family
        self.assertIn('<optgroup label="EOE">', html)
        self.assertIn('data-auto-description', html)

    def _post(self, **over):
        data = {"family": "D", "sheet": SteelSheet.objects.get(code="02").pk, "nature": "1", "ref_type": "1", "cut_code": "02",
                "phase": "1", "execution": "2", "description": ""}
        data.update(over)
        return self.client_as("methods").post("/psf/new/", data)

    def test_valid_code_is_created_with_a_generated_description(self):
        self.assertEqual(self._post().status_code, 302)
        psf = PSFCode.objects.get(cut_code="02", execution="2")
        self.assertEqual(psf.code[0], "D")
        self.assertIn("Coupe quinconce", psf.description)
        self.assertNotIn("Découpe — Découpe", psf.description)

    def test_dependent_values_are_validated_by_the_server_too(self):
        before = PSFCode.objects.count()
        self.assertEqual(self._post(phase="3").status_code, 200)               # phase 3 exists for V only
        self.assertEqual(self._post(cut_code="20").status_code, 200)           # 20 is a disc cut, ref type is flan
        self.assertEqual(self._post(nature="2").status_code, 200)              # sheet 02 is tinplate
        self.assertEqual(PSFCode.objects.count(), before)

    def test_a_value_added_to_a_list_becomes_a_valid_psf_segment(self):
        ReferenceValue.objects.create(list_key="psf_cut", code="05", label="3 pièces Ø80 mm", group="Flan",
                                      parent=self.rv("psf_ref_type", "1"))
        self.assertEqual(self._post(cut_code="05").status_code, 302)

    def test_archived_value_leaves_the_select_but_old_records_still_read_it(self):
        self._post()                                                           # 02 / 1 / 02 / 1 / 2 : new code
        phase = self.rv("psf_phase", "1", "D")
        phase.is_active = False
        phase.save()
        html = self.client_as("methods").get("/psf/new/").content.decode()
        self.assertNotIn("1 — Découpe</option>", html)
        self.assertContains(self.client_as("methods").get("/psf/"), "Découpe")

    def test_sheet_end_and_rate_forms_use_lists(self):
        c = self.client_as("methods")
        sheet = c.get("/sheets/new/").content.decode()
        self.assertRegex(sheet, r'<select[^>]*name="nature"')
        self.assertRegex(sheet, r'<select[^>]*name="grade"')
        self.assertIn("TH550", sheet)
        end = c.get("/ends/new/").content.decode()
        self.assertRegex(end, r'<select[^>]*name="designation"')
        self.assertRegex(end, r'<select[^>]*name="end_type"')
        rate = c.get("/rates/new/").content.decode()
        for name in ("category", "rate_unit"):
            self.assertRegex(rate, rf'<select[^>]*name="{name}"')
        self.assertRegex(self.client_as("admin").get("/rates/new/").content.decode(), r'<select[^>]*name="currency"')

    def test_sheet_grade_must_match_the_nature(self):
        c = self.client_as("methods")
        r = c.post("/sheets/new/", {"code": "15", "thickness_mm": "0.2", "width_mm": "900", "length_mm": "800",
                                    "nature": "tinplate", "grade": "TH435-CA", "default_supply": "coil", "is_active": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "appartient pas")

    def test_new_nature_flows_to_sheets_and_psf(self):
        ReferenceValue.objects.create(list_key="steel_nature", code="alu", label="Aluminium", extra="3")
        self.assertIn("Aluminium", self.client_as("methods").get("/sheets/new/").content.decode())
        self.assertEqual(refs.nature_code("3"), "alu")
        clash = ReferenceValue(list_key="steel_nature", code="alu2", label="Doublon", extra="3")
        with self.assertRaises(Exception):
            clash.full_clean()
