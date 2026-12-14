"""Machine limits edited as dynamic line items (formset) instead of a JSON text box."""
import io

from django.contrib.auth.models import User
from django.core.management import call_command
from django.test import Client, TestCase

from catalog.forms import limits_to_lines
from catalog.models import MachineSpec


def management(prefix="limits", total=0, initial=0):
    return {f"{prefix}-TOTAL_FORMS": total, f"{prefix}-INITIAL_FORMS": initial, f"{prefix}-MIN_NUM_FORMS": 0,
            f"{prefix}-MAX_NUM_FORMS": 1000}


def line(i, parameter, kind="range", lo="", hi="", value="", delete=False):
    d = {f"limits-{i}-parameter": parameter, f"limits-{i}-kind": kind, f"limits-{i}-min_value": lo,
         f"limits-{i}-max_value": hi, f"limits-{i}-value": value}
    if delete:
        d[f"limits-{i}-DELETE"] = "on"
    return d


class MachineLimitLines(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_initial_data", stdout=io.StringIO())
        for role in ("methods", "viewer"):
            u = User.objects.create_user(role, password="pw")
            u.profile.role = role
            u.profile.save()

    def post(self, path, lines, **identity):
        c = Client()
        c.force_login(User.objects.get(username="methods"))
        data = {"code": "T1", "name": "Test machine", "vendor": "ACME", "role": "slit", **identity}
        body = {}
        for i, l in enumerate(lines):
            body.update(l)
        return c.post(path, {**data, **management(total=len(lines)), **body})

    def role_value(self):
        return MachineSpec.Role.values[0]

    def test_form_has_no_json_box_but_line_items_and_an_empty_template(self):
        c = Client()
        c.force_login(User.objects.get(username="methods"))
        html = c.get("/machines/new/").content.decode()
        self.assertNotIn('name="limits"', html)
        self.assertNotIn("Limites (JSON)", html)
        for token in ("limits-TOTAL_FORMS", "limit-empty-row", "add-limit", "limits_builder.js", "__prefix__"):
            self.assertIn(token, html)

    def test_edit_page_lists_the_stored_limits_as_lines(self):
        m = MachineSpec.objects.get(code="HL1200")
        c = Client()
        c.force_login(User.objects.get(username="methods"))
        html = c.get(f"/machines/{m.pk}/").content.decode()
        self.assertRegex(html, r'<option value="coil_width_mm" selected')
        self.assertIn('name="limits-0-min_value"', html)
        self.assertEqual(int(__import__("re").search(r'name="limits-INITIAL_FORMS" value="(\d+)"', html).group(1)),
                         len(limits_to_lines(m.limits)[0]))

    def test_create_builds_the_json_from_ranges_and_values(self):
        r = self.post("/machines/new/", [line(0, "sheet_width_mm", "range", "650", "1150"),
                                         line(1, "thickness_mm", "range", "0.125", "0.525"),
                                         line(2, "max_cuts_per_min", "value", value="70")], role=self.role_value())
        self.assertEqual(r.status_code, 302, getattr(r, "content", b"")[:200])
        m = MachineSpec.objects.get(code="T1")
        self.assertEqual(m.limits, {"sheet_width_mm": [650, 1150], "thickness_mm": [0.125, 0.525], "max_cuts_per_min": 70})

    def test_edit_deletes_and_adds_lines_and_keeps_the_rest(self):
        m = MachineSpec.objects.get(code="SGS120")
        stored = dict(m.limits)
        lines = [line(0, "sheet_width_mm", "range", "650", "1100"),
                 line(1, "thickness_mm", "range", "0.14", "0.4", delete=True),
                 line(2, "gripper_margin_mm", "value", value="3")]
        r = self.post(f"/machines/{m.pk}/", lines, code="SGS120", name=m.name, vendor=m.vendor, role=m.role)
        self.assertEqual(r.status_code, 302)
        m.refresh_from_db()
        self.assertEqual(m.limits, {"sheet_width_mm": [650, 1100], "gripper_margin_mm": 3})
        self.assertNotEqual(m.limits, stored)

    def test_validation_errors_stay_on_the_form(self):
        before = dict(MachineSpec.objects.get(code="HL1200").limits)
        cases = [([line(0, "sheet_width_mm", "range", "900", "800")], "dépasse"),                      # min > max
                 ([line(0, "sheet_width_mm", "range", "650", "")], "obligatoires"),                    # half a range
                 ([line(0, "gripper_margin_mm", "value", value="")], "obligatoire"),                   # no value
                 ([line(0, "sheet_width_mm", "range", "1", "2"), line(1, "sheet_width_mm", "range", "3", "4")], "deux fois"),
                 ([line(0, "", "range", "1", "2")], "Choisissez le paramètre"),
                 ([line(0, "strips", "value", value="4")], "plage")]                                  # engine reads a range
        for lines, text in cases:
            r = self.post("/machines/new/", lines, code="BAD", role=self.role_value())
            self.assertEqual(r.status_code, 200, text)
            self.assertContains(r, text)
        self.assertFalse(MachineSpec.objects.filter(code="BAD").exists())
        self.assertEqual(MachineSpec.objects.get(code="HL1200").limits, before)

    def test_blank_extra_lines_are_ignored(self):
        r = self.post("/machines/new/", [line(0, "diameter_mm", "range", "45", "360"), line(1, "", "range")],
                      role=self.role_value())
        self.assertEqual(r.status_code, 302)
        self.assertEqual(MachineSpec.objects.get(code="T1").limits, {"diameter_mm": [45, 360]})

    def test_legacy_entries_that_are_not_numbers_are_preserved(self):
        m = MachineSpec.objects.create(code="OLD", name="Old", role=self.role_value(), limits={"note": "x", "strips": [2, 20]})
        lines, preserved = limits_to_lines(m.limits)
        self.assertEqual(preserved, {"note": "x"})
        r = self.post(f"/machines/{m.pk}/", [line(0, "strips", "range", "2", "24")], code="OLD", name="Old", role=m.role)
        self.assertEqual(r.status_code, 302)
        m.refresh_from_db()
        self.assertEqual(m.limits, {"note": "x", "strips": [2, 24]})

    def test_a_parameter_added_to_the_list_is_available_in_the_lines(self):
        from catalog.models import ReferenceValue
        ReferenceValue.objects.create(list_key="machine_limit", code="oven_temp_c", label="Température du four", group="value", extra="°C")
        c = Client()
        c.force_login(User.objects.get(username="methods"))
        html = c.get("/machines/new/").content.decode()
        self.assertIn("Température du four", html)
        self.assertIn('data-group="value"', html)
        r = self.post("/machines/new/", [line(0, "oven_temp_c", "value", value="220")], role=self.role_value())
        self.assertEqual(r.status_code, 302)
        self.assertEqual(MachineSpec.objects.get(code="T1").limits, {"oven_temp_c": 220})

    def test_viewer_cannot_edit(self):
        c = Client()
        c.force_login(User.objects.get(username="viewer"))
        self.assertEqual(c.get("/machines/new/").status_code, 403)
