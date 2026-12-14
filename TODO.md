# TODO — align code (v1.1 flan-level, 6 steps) with spec/requirements v1.5 (7 phases)
Gap found: code has cut_output, 2 machines (SGS120, MS4), no Hengli, no supply form, no coil margin/scrap,
no end source/coatings, no rate profiles, PSF cut ranges still shifted (20-29 / 30-49).

## A. Models + migrations (done)  (catalog -> formats -> planning)
- [x] A1 catalog.SteelSheet: default_supply, coil_scrap_pct, coil_trim_mm
- [x] A2 catalog.EndSpec: source (bought/stamped), end_coatings M2M(MaterialRate coating)
- [x] A3 catalog.MachineSpec: role coil_cut/print_line/flan_cut, default_profile FK; rate_per_min removed
- [x] A4 catalog.MachineRateProfile (new) ; PSF cut ranges 01-10 / 20-29 DRD / 30-39 END / 40-49 EOE
- [x] A5 formats.CanFormat: drop cut_output ; RoutingStep 7 stages + rate_profile FK
- [x] A6 planning.ProductionOrder: supply_form, coil_trim_mm, bottom_end_source, top_lid_source, rate_profiles
- [x] A7 planning.LineCheck: LIM-1..5 re-numbered + rate_profile FK
- [x] A8 regenerate 0001 migrations (no prod data) + makemigrations --check

## B. signals (done)  (catalog, formats, planning, core)
- [x] B1 profile protection (used by issued order => no edit/delete) ; default-profile uniqueness
- [x] B2 routing auto-created with 7 steps + default profiles ; audit hooks for new models

## C. utils / engine  (formats/utils.py, planning/engine/*)
- [x] C1 types.py (SheetIn supply/trim/scrap, EndIn source/coatings, RateProfileIn, drop cut_output)
- [x] C2 coating.py full sheet ; lines.py 3 machines + profiles + LIM-1..5 + hours
- [x] C3 planner.py: coil line 2d, end varnish lines, HOURS_HL, W-COILSCRAP, W-END-COATING
- [x] C4 serialize.py ; geometry bands/strips for preview

## D. services / forms / urls / views / api / seed / presenters / reports / printing
- [x] D1 services.py (build inputs, freeze profiles/supply/end source)
- [x] D2 forms (sheet, end, machine profile, format, order overrides)
- [x] D3 urls + views (profile CRUD/archive) ; api
- [x] D4 seed_data (Hengli, 3 profile sets, 12 sheets supply, ends source) + calibration
- [x] D5 presenters (stepper 7 phases, warnings), reports, printing

## E. templates + JS
- [x] E1 sheet/end/machine/profile pages ; format detail/routing ; order form/detail/stepper ; line-check ; nesting bands
## F. tests, README, repackage zip (done: 172 tests green, README updated)

## Status after stage 2 (engine, services, seed, forms, catalog/format views+urls): engine reproduces TC-26 hours
(7.66 / 3.27 / 15.43 h; 4/4 ON 2.92 / 1.23 / 5.79 h) and TC-24 (Thon: W-LINE-SGS-BODY). 28 old tests still fail
(they test v1.1 cut_output / SGS-only line check) -> rewritten in stage F.
Remaining: D5 presenters / printing / reports / ui labels ; E templates + JS ; F tests, README, final zip.

## G. Follow-up decisions (done: 176 tests, 175 green + 1 skipped)
- [x] G1 coil loss (line 2d) in order scrap %, scrap-breakdown report, dashboard, scrap cost ; LossBreakdown.coil_kg (migration 0002)
- [x] G2 closing a coil order: sheet kg and/or coil kg, each with its own variance
- [x] G3 requirements 16.1 line utilisation = slowest of the three machines
- [x] G4 stamped ends: END_STEEL_B/L line ; stamped end-piece line unpriced (no double cost)
- [x] G5 unit price / amount of END_VAR_* lines now shown in the BOM

## Open
- Should stamped-end skeleton / margin / coil loss also count in the order scrap % and scrap cost? (today: body only;
  the scrap-breakdown report does include them)

## H. Render deployment (done)
- [x] WhiteNoise, gunicorn, DATABASE_URL, proxy / host / CSRF settings ; render.yaml ; build.sh
- [x] admin account created by seed_initial_data (--if-empty keeps edited reference data on redeploy)
- [ ] company logo: needs persistent media storage and serving in production

---------------------------------------------------------------------------------------------------------
## I. UX / referential fixes (Dec 2026 review) — detailed plan, implemented in this order

### I1. Value lists (referentials) that feed every business select  — "full CRUD for every select"
Decision: only enumerations that are *data* become admin-editable. Enumerations that carry engine / permission
semantics (machine role, rounding mode, supply form, stroke mode, order and format statuses, user roles...) stay
fixed in code and are shown as "system values" on the lists index (they cannot be extended without engine work).
- [x] I1.1 `catalog.ReferenceValue` (list_key, code, label FR/EN, parent FK, group, extra, sort_order, is_system, is_active)
      + constraints + migration `0002` (schema) and `0003` (data: PSF workbook values, natures, grades, end designations,
      currencies, rate categories/units, machine-limit parameters).
- [x] I1.2 `catalog/references.py`: registry of the lists (key, title, parent list, code rule, who may edit, usage check),
      helpers `choices(key)`, `label(key, code)`, request-scoped label cache, `ref_label` template filter.
- [x] I1.3 New capability `manage_lists` (admin + methods engineer); currency list also editable by purchasing.
- [x] I1.4 Generic views + urls + templates: index of lists, list view (filter, archived toggle), create, edit, archive/restore,
      delete (only when unused), `api/lists/<key>/` quick-add (JSON) ; sidebar entry "Listes de valeurs" ; audit + i18n.
- [x] I1.5 Guard rails: code immutable once used, system rows cannot be deleted/archived, unique code per (list, parent),
      format of the code per list (1 letter, 1 digit, 2 digits...), in-use counts shown, archived values hidden from selects
      but still displayed on existing records.
- [x] I1.6 `ReferenceSelect` widget (option `data-parent`, `<optgroup>` by group, `data-ref-list`) + `static/js/ref_select.js`:
      dependent filtering (phase/execution by family, cut code by reference type) and the "+" quick-add modal
      (shown only to roles that may edit the list) so a new option appears in the select immediately.
- [x] I1.7 Wire the lists into the existing models/forms:
      PSFCode (family, nature, ref_type, cut_code, phase, execution), SteelSheet (nature, grade), EndSpec (end_type,
      designation), MaterialRate (category, rate_unit, currency), RatePriceForm currency, PSF filter form.
      Remove the hard-coded PSF_RULES / PSF_CUT_RANGES (validation reads the lists), keep `get_X_display()` helpers.

### I2. PSF code builder: every segment is a select
- [x] I2.1 Famille, Nature, Type de référence, Code de coupe, Phase, Exécution = `<select>` fed by the lists
      (Code de coupe grouped Flan / DRD / END / EOE; Phase and Exécution depend on the Famille; Code de coupe on the Type de référence).
- [x] I2.2 Nature follows the chosen sheet (Dimension) automatically.
- [x] I2.3 Description is generated live from the six labels (editable override, left empty = generated server side).
- [x] I2.4 `/api/psf/` and `describe_psf` read labels from the lists; filter form on the list page uses the lists too.

### I3. Format form: thickness
- [x] I3.1 Read-only "Épaisseur (mm)" next to the sheet select + sheet summary line (W × L, nature, grade, mass), updated on change.
- [x] I3.2 Thickness column on the format list and in the format detail header; sheet option label shows `t × W × L` with units.
- [x] I3.3 "Gérer" links next to the FK selects (sheet, bottom end, lid) toward their own list/edit pages.

### I4. Machine limits: dynamic line items instead of a JSON text box
- [x] I4.1 `machine_limit` list = the parameters (key, French label, unit, default kind range / value).
- [x] I4.2 Django formset (`MachineLimitFormSet`) — parameter select, kind (plage / valeur), min, max / value, delete — built on the
      factory ERP formulation pattern (management form, empty-form template, add button, re-indexing, delete toggle).
- [x] I4.3 Server builds and validates the `limits` dict (min ≤ max, numbers, no duplicate parameter); legacy keys are kept and shown.
- [x] I4.4 Live read-only JSON preview under the table ; machine form page explains each machine's expected parameters.
- [x] I4.5 (stretch) same builder for the calibration record `expected` / `tolerance` JSON boxes.

### I5. Order form preview: layouts
- [x] I5.1 Engine: `circle_layout()` returns the real orientation and cell shape; end geometry carries `cell` (hexagon / square, pitch, angle).
- [x] I5.2 Engine: body geometry carries the uncoated soldering margins — w/2 on each side of the flan (default w = 10 mm → 5 + 5).
- [x] I5.3 `nesting_view.js`: draw hexagonal cells (hatched geometric loss) with the circles inside for **Quinconce**, square cells for
      **Droite**; draw the two uncoated margins on every flan; legend; tabs Corps / Fond / Couvercle.
- [x] I5.4 Order form: switching the layout toggle selects the matching tab (Quinconce → Fond hexagons, Droite → Corps margins);
      same drawing on the end layout panel (`layout_panel.js`) and on the order detail page.
- [x] I5.5 Tests on the geometry payload (hex orientation, margins, straight fallback).

### I6. Mobile-first shell
- [x] I6.1 Sidebar becomes an off-canvas drawer below 992 px + hamburger button in the top bar, backdrop, ESC / link / backdrop close,
      focus handling, `aria-expanded`, scroll lock ; sticky sidebar from 992 px.
- [x] I6.2 Top bar: truncating department name, compact language switch, user chip reduced to the icon on phones, no horizontal overflow.
- [x] I6.3 Responsive pass: form grids `minmax(min(260px,100%),1fr)`, page padding, KPI grid, tables in scroll wrappers,
      sticky previews become static on small screens, toast width.

### I7. Tests, docs, packaging
- [x] I7.1 Tests: lists CRUD + permissions + protection, PSF selects + dependent validation, format thickness, machine formset,
      geometry payload, hamburger markup. Existing tests adapted. Full suite green.
- [x] I7.2 README + TODO ticked, `makemigrations --check`, zip re-packaged.

### Notes on the implementation (Dec 2026)
- Description of a PSF code stays a text input: it is *composed* from the six labels, so it is pre-filled live and can be
  overridden; left empty the server generates it.
- Fixed enumerations (machine role, rounding mode, supply form, layout, statuses, user roles) are listed read-only on
  « Listes de valeurs » because the engine / permissions branch on them.
- The nesting preview showed identical drawings for Droite and Quinconce because the layout only affects the *ends* while the
  preview drew the body only; it now has Corps / Fond / Couvercle tabs, the layout toggle selects the matching tab.
- Positions that fit on the end sheet but are not used by the calibrated count are sent as `spare` and drawn faded.
- Value lists are seeded by migration `catalog.0003` and by `seed_initial_data` (idempotent, edits are kept).
