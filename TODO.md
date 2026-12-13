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
