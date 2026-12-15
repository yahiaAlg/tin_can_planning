# Tin Can Production Planning — Django backend

Function-based views, Post-Redirect-Get, Django `User` + OneToOne `UserProfile`, no PDF library
(printable pages are HTML templates with `@media print` rules). Templates follow the supplied design system (Bootstrap 5, Bootstrap Icons, Chart.js 4, French by default); they are
built step by step. Done: shell, partials, filters, login, error pages, dashboard, catalog pages (sheets, ends with layout comparison, rates, PSF builder, machines), format pages (list, detail, builder with live preview, consumables, routing, confirmations, calibration, yield, calibration report), order workspace (list, form with live preview, detail with SVG nesting, line check, BOM with calculation trail and loss bars, sticky action bar), approvals (list, decision), cancel and close pages, print specifications (list, form), printable pages (Mise au Mille and purchasing variant), the six reports, settings, company, audit log and user pages. Every planned template is written.

## Setup
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_initial_data      # sheets, ends, rates, machines, 4 preset formats (idempotent)
python manage.py createsuperuser        # superusers act as Administrator
python manage.py runserver
```
Environment: `DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (0 in production), `DJANGO_ALLOWED_HOSTS`,
`DB_ENGINE=postgres` with `DB_NAME/DB_USER/DB_PASSWORD/DB_HOST/DB_PORT`.
Templates live in `templates/`, assets in `static/` (CDN for Bootstrap, icons, fonts, Chart.js).

## Tests
```bash
python manage.py test        # 178 tests: engine figures of the spec (v1.5) + end-to-end workflow, rate profiles, roles, APIs, audit
```

## Order screens
`planning/presenters.py` holds the display-only helpers (French warning texts, line-check cards, stepper, loss-bar shares,
calculation trails): nothing there recomputes a stored quantity. `static/js/nesting_view.js` is the one SVG renderer
(order page and order form); it draws server coordinates only. Prices are omitted server-side per role.

## Print and reports
`/orders/<id>/print/` is the Mise au Mille (black and white grid, `@media print`, sheet drawings as server-side SVG from the stored
geometry, `planning/printing.py`); `?variant=purchasing` adds Théorique / Perte / Total and, for the roles allowed, unit prices and amounts
(the standard sheet never carries prices). Reports live at `/reports/<name>/` with server-side filters (`planning/reports.py: FILTERS`);
charts are drawn by `static/js/reports.js` from the stored figures only.

## Messages
Flashed messages and service errors are written in English in the code and shown through `core/i18n.py` (`tr`, filter `msg` in
`partials/messages.html`): French by default, English as written. Add a line to `FR` or `PATTERNS` for a new message; an unknown text is
shown as written. Page templates are French only; the EN switch changes messages and Django's own texts, not the page labels.

## Apps
| App | Content |
|---|---|
| `core` | `CompanyInformation` (identity, NIF/NIS/RC/AI, TVA), `SystemSetting`, `DocumentSequence`, immutable `AuditLog`, audit signals, `audit.py` (current user, `log_action`), dashboard, settings, audit views |
| `accounts` | `UserProfile` + roles, role → capability matrix (`permissions.py`), login / users |
| `catalog` | `SteelSheet`, `EndSpec`, `MaterialRate` (versioned), `PSFCode`, `MachineSpec` (3 machines, `role`), `MachineRateProfile` (speed profiles), steel supply / coil margin on sheets, end source and coatings on ends |
| `formats` | `CanFormat` (versions), `FormatConsumable`, `CalibrationRecord`, `RoutingStep`, `SupplierConfirmation`; release / calibration utilities |
| `planning` | `PrintSpec`, `ProductionOrder`, `BOMLine`, `LossBreakdown`, `OrderApproval`, `LineCheck`; `engine/` (pure calculation), `services.py` (workflow), `reports.py`, `api.py` |

## Seven phases, three machines, rate profiles (spec v1.5)
Routing is fixed: 1 coil cut (Hengli HL-1200BS3, `HL1200`) · 2 coat and 3 print (MetalStar 4, `MS4`) · 4 flan cut (SGS.120, `SGS120`) ·
5 weld · 6 powder · 7 seam. A *bundle* supply skips phase 1 (no LIM-1, no Hengli hours, no coil line). A *coil* supply adds the
`STEEL_COIL` line: `M_coil = M_sheets / (1 − σ) · (W + m_w) / W` (margin and scrap from the sheet, overridable per order).
Coating and ink are computed on the full sheet. Stamped ends (`EndSpec.source`) add end-varnish lines and MetalStar hours for the
coatings ticked on the end; bought ends add none. Speeds exist only as `MachineRateProfile` rows: a machine's rate is the slowest of its
limits (sheets/h, strokes/min ÷ strokes per sheet, line speed ÷ sheet length). Profile resolution: order selection → routing step
default → machine default. A profile used by an issued order is locked (archive it and create a new one). Line checks are
LIM-1 (Hengli range on coil width = W + margin), LIM-2 (MetalStar), LIM-3/LIM-4 (SGS sheet, body), LIM-5 (slowest machine vs press).
Order options: `supply_form`, `coil_trim_mm`, `bottom_end_source`, `top_lid_source`, `rate_profiles` (also accepted by `POST /api/calc/preview/`).

## Business rules enforced by signals
Released formats are read-only (new version instead) and need a passing calibration or a written yield
confirmation; new rate versions supersede the old; order references `OF-YYYY-NNNN`; status transitions;
issued orders are frozen (only status, actuals, cancel reason, BOM prices can change); approval request is opened
when an order enters *pending approval*; every create / update / calculate / approve / issue / cancel / export
and login is written to the audit log.

## JSON endpoints (fetch / XHR only)
`POST /api/calc/preview/` · `GET /api/orders/<id>/nesting/` · `GET /api/orders/<id>/line-check/` ·
`GET /api/psf/` · `POST /api/formats/geometry/` · `GET /api/reports/<name>/`

## Template names used by the views
`accounts/{login,user_list,user_form,user_password}`, `core/{dashboard,settings,company_form,audit_log}`,
`catalog/{sheet,end,rate,psf,machine}_{list,form}` + `rate_price_form` + `profile_form`,
`formats/{format_list,format_detail,format_form,consumables_form,routing_form,confirmation_form,calibration_form,yield_form,calibration_report}`,
`planning/{order_list,order_form,order_detail,order_cancel,order_close,order_print,approval_list,approval_form,printspec_list,printspec_form}`,
`planning/reports/{scrap-breakdown,layout-comparison,consumption,cost-summary,rate-history,line-check}`.

## Approval rule: an order needs approval when a threshold is set (`approval_threshold_pct`) and either the scrap
tolerance or the estimated steel scrap % (coil edge trim, head and tail included) exceeds it (the spec words both readings). No threshold, no approval.

## Open data items (see `python manage.py seed_initial_data` output)
Sheet natures and grades, sheets of the preset lids, and the 1/2H OF pallet figure (printed 290, computed 289:
tolerance ±1 recorded in its calibration record).

## Order screens (step 4)
`templates/planning/{order_list,order_form,order_detail}.html`, `static/js/{nesting_view,order_detail,order_form}.js`.
`planning/presenters.py` holds the display-only helpers (French warning texts, line-check cards, stepper, loss-bar shares,
calculation-trail content, issue-button state). `nesting_view.js` is the single SVG renderer (workspace and form preview):
it draws server coordinates only. The BOM shows French designations by code (`core.ui.BOM_NAMES_FR`); stored designations
and the CSV keep the engine's wording. Rate-version rows never carry unit prices.

## Coil loss, coil closure, stamped ends
Run `python manage.py migrate` (0002 adds `LossBreakdown.coil_kg`) and recalculate open orders.
Coil loss counts as scrap. A coil order closes with sheet kg, coil kg, or both. A stamped end has a steel line
(`END_STEEL_B/L`) and its piece line carries no price.

## Deploy on Render
1. Push this folder as the repository root (otherwise add `rootDir` to `render.yaml`).
2. Render → New → Blueprint → select the repository. Enter the admin password when asked (8+ characters, not common).
3. Sign in at the `.onrender.com` address as `admin`.

`build.sh` installs, collects static files, migrates and runs `seed_initial_data --if-empty`: reference data goes into
an empty database only, and the admin is created from `DJANGO_SUPERUSER_USERNAME` / `_PASSWORD` / `_EMAIL` if missing.
An existing account is never changed. A custom domain goes in `DJANGO_ALLOWED_HOSTS` and
`DJANGO_CSRF_TRUSTED_ORIGINS` (`https://...`).

Free plan limits: the database expires 30 days after creation, the service sleeps when idle, and uploaded files (the
company logo) are lost on redeploy. The logo is also not served with `DJANGO_DEBUG=0`.


## Value lists, line-item builders and responsive shell (Dec 2026)

- **Listes de valeurs** (`/lists/`, sidebar « Référentiels »): every select that holds data is fed by an editable list —
  PSF families / natures / reference types / cut codes / phases / executions, steel natures and grades, end types and
  designations, currencies, rate categories and units, machine-limit parameters. Admin and Methods may add, edit, archive
  and delete (Purchasing also edits currencies). A value in use keeps its code and cannot be deleted (archive it);
  system values read by the calculation are protected. Next to each select, the **+** button adds a value without leaving the
  form and the gear opens the list in a new tab. Code: `catalog/references.py`, `catalog/reference_defaults.py`.
- **Machine limits** are line items (parameter, plage / valeur, min, max) validated on the server; the same builder edits the
  printed values of the calibration record. Pattern: management form + empty-form template + add / delete, as in the ERP.
- **Order preview**: tabs Corps / Fond / Couvercle; Quinconce draws hexagonal cells with the circles inside, Droite square
  cells; the flans show the two uncoated soldering margins (w / 2 each side, 5 + 5 mm for w = 10).
- **Shell**: mobile-first off-canvas sidebar with a hamburger button (Esc, backdrop and link close it, focus is kept inside).
- After pulling these changes run `python manage.py migrate` (creates `ReferenceValue` and seeds the lists).


## Languages (French / English)

The interface is French by default, with an English version selected by the FR / EN switch of the top bar (standard Django i18n).

- **Source texts are French.** Templates use `{% trans %}` / `{% blocktrans %}`, Python uses `gettext` / `gettext_lazy` / `ngettext`,
  and the scripts in `static/js` use `gettext()` / `interpolate()`. The French text itself is the message id.
- **English translations** live in `locale/en/LC_MESSAGES/django.po` (pages, forms, messages) and `djangojs.po` (scripts).
  The compiled `.mo` files are committed, so deployment needs no gettext tools.
- **Adding or changing a text:** write it in French in the code, then run `scripts/update_translations.sh` (needs GNU gettext locally),
  fill in the empty `msgstr` entries of the `.po` files and let the script compile them.
- Reference-list values (steel natures, machine limits…) are database data: they show their *English label* field in English;
  when it is empty, the catalog is used (`catalog/seed_labels.py` lists the default French labels so they can be translated).
- Messages of the calculation engine and model validations are written in English and translated to French by `core/i18n.py`.
- Do not use a French text that is also an English word of Django's own catalog as a message id for a different meaning
  (for example "active"): Django's French catalog would translate it. Check the French pages after adding such a word.
