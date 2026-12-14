import os
from decimal import Decimal as D

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from catalog.models import (EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, ReferenceValue,
                            SteelSheet)
from catalog.reference_defaults import seed as seed_reference_values
from core import seed_data as sd
from core.models import CompanyInformation, SystemSetting
from formats import utils as format_utils
from formats.models import CalibrationRecord, CanFormat, FormatConsumable


class Command(BaseCommand):
    help = "Load the initial data of the specification (idempotent). Prices, inks and waste factors stay empty."

    def add_arguments(self, parser):
        parser.add_argument("--if-empty", action="store_true",
                            help="Load the reference data only into an empty database, so a redeploy never overwrites "
                                 "edited values. The admin account is checked either way.")

    @transaction.atomic
    def handle(self, *args, **options):
        seed_reference_values(ReferenceValue)       # value lists: only missing rows are added, edits are kept
        if options["if_empty"] and SteelSheet.objects.exists():
            self.stdout.write("Reference data already present: left untouched.")
        else:
            self._seed_reference_data()
        self._seed_admin()

    def _seed_admin(self):
        """Create the administrator from DJANGO_SUPERUSER_USERNAME / _PASSWORD / _EMAIL. An existing account is
        never modified, so a password changed in the application survives the next deploy."""
        User = get_user_model()
        username = os.environ.get("DJANGO_SUPERUSER_USERNAME") or "admin"
        password = os.environ.get("DJANGO_SUPERUSER_PASSWORD")
        email = os.environ.get("DJANGO_SUPERUSER_EMAIL", "")
        existing = User.objects.filter(username=username).first()
        if existing:
            if existing.is_superuser:
                self.stdout.write(f"Admin '{username}' already exists: left untouched.")
            else:
                self.stdout.write(self.style.WARNING(f"User '{username}' exists but is not an admin: left untouched."))
            return
        if not password:
            self.stdout.write(self.style.WARNING("No admin created: set DJANGO_SUPERUSER_PASSWORD and run again."))
            return
        try:
            validate_password(password, User(username=username, email=email))
        except ValidationError as exc:
            raise CommandError("DJANGO_SUPERUSER_PASSWORD rejected: " + " ".join(exc.messages))
        User.objects.create_superuser(username=username, email=email, password=password)   # profile role: admin
        self.stdout.write(self.style.SUCCESS(f"Admin '{username}' created."))

    def _seed_reference_data(self):
        out = self.stdout.write
        for key, (value, desc) in sd.SETTINGS.items():
            SystemSetting.objects.get_or_create(key=key, defaults={"value": value, "description": desc})
        CompanyInformation.load()

        sheets = {}
        for code, t, w, l, nature, grade, active in sd.SHEETS:
            sheets[code], _ = SteelSheet.objects.update_or_create(
                code=code, defaults=dict(thickness_mm=D(t), width_mm=D(w), length_mm=D(l), nature=nature,
                                         grade=grade, is_active=active))
        for m in sd.MACHINES:
            MachineSpec.objects.update_or_create(code=m["code"], defaults={k: v for k, v in m.items() if k != "code"})
        for mcode, label, per_h, strokes, mode, fixed, speed, is_default in sd.PROFILES:
            MachineRateProfile.objects.update_or_create(
                machine=MachineSpec.objects.get(code=mcode), label=label,
                defaults=dict(max_sheets_per_hour=D(per_h), strokes_per_min=D(strokes) if strokes else None,
                              strokes_per_sheet_mode=mode, strokes_per_sheet=fixed,
                              line_speed_m_min=D(speed) if speed else None, source="catalogue",
                              is_default=is_default, is_active=True))
        for code, cat, name, value, unit in sd.RATES:
            MaterialRate.objects.update_or_create(
                code=code, effective_from=sd.MM02_DATE,
                defaults=dict(category=cat, designation=name, rate_unit=unit,
                              rate_value=D(value) if value is not None else None))

        ends, to_confirm = {}, []
        for ref, typ, dia, desig, sheet, pieces, jc, unsure in sd.ENDS:
            ends[ref], _ = EndSpec.objects.update_or_create(reference=ref, defaults=dict(
                end_type=typ, diameter_mm=D(dia), designation=desig, sheet=sheets[sheet],
                pieces_per_sheet_cal=pieces, layout="straight", joint_compound_g_per_pc=D(jc)))
            if unsure:
                to_confirm.append(ref)

        for code, ref_type, cut in sd.PSF_CODES:
            sheet = sheets[code]
            PSFCode.objects.get_or_create(family="D", sheet=sheet, nature="1", ref_type=ref_type, cut_code=cut,
                                          phase="1", execution="1")

        released, problems = 0, []
        for f in sd.FORMATS:
            if CanFormat.objects.filter(code=f["code"]).exists():
                continue
            fmt = CanFormat.objects.create(
                code=f["code"], designation=f["designation"], diameter_mm=D(f["d"]), height_mm=D(f["h"]),
                sheet=sheets[f["sheet"]], seam_overlap_mm=D(f["w"]), calibrated_flans_per_sheet=f["n_cal"],
                cans_per_pallet=f["cpp"], pads_per_pallet=f["pads"], bottom_end=ends[f["bottom"]],
                top_lid=ends[f["lid"]], consumable_mode="manual")
            for item, rate in f["rates"].items():
                FormatConsumable.objects.create(
                    can_format=fmt, material=MaterialRate.objects.filter(code=item).latest("effective_from"),
                    rate_per_can=D(rate), source="measured")
            CalibrationRecord.objects.create(can_format=fmt, expected=f["expected"],
                                             tolerance=sd.CALIBRATION_TOLERANCE)
            try:
                format_utils.release_format(fmt)
                released += 1
            except ValidationError as exc:
                problems.append(f"{fmt}: {' '.join(exc.messages)}")

        out(self.style.SUCCESS(
            f"Seed done: {SteelSheet.objects.count()} sheets, {EndSpec.objects.count()} ends, "
            f"{MaterialRate.objects.count()} rates, {MachineSpec.objects.count()} machines, "
            f"{MachineRateProfile.objects.count()} rate profiles, "
            f"{PSFCode.objects.count()} PSF codes, {released} preset formats released in this run."))
        for p in problems:
            out(self.style.ERROR("NOT RELEASED: " + p))
        out(self.style.WARNING("TO CONFIRM with the business (not in the specification):"))
        out("  - sheet nature is set to tinplate and grades are blank for all sheets (workbook not supplied);")
        out("    code 09 (duplicate of 08) is stored as ECCS and inactive to respect the unique constraint;")
        out("  - sheets of these lids are assumed equal to their bottom end's sheet, pieces per sheet empty: "
            + ", ".join(to_confirm) + ";")
        out("  - Couvercle EOE Ø52 has no joint compound rate in the sources (0 g/pc);")
        out("  - JC is part of the calibration record of 1/2H OF only (the printed value of the others is unknown).")
