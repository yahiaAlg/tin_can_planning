from django.contrib import admin, messages

from core.admin_utils import ValidationSafeAdmin

from .models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, SteelSheet


@admin.register(SteelSheet)
class SteelSheetAdmin(ValidationSafeAdmin, admin.ModelAdmin):
    list_display = ("code", "nature", "grade", "thickness_mm", "width_mm", "length_mm", "mass_kg", "default_supply",
                    "coil_trim_mm", "coil_scrap_pct", "is_active")
    list_filter = ("nature", "default_supply", "is_active")
    search_fields = ("code", "grade")
    readonly_fields = ("mass_kg",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        duplicates = obj.find_duplicates()
        if obj.pk and duplicates:
            self.message_user(request, "W-DUP-DIM: same dimensions as " + ", ".join(s.code for s in duplicates),
                              level=messages.WARNING)


@admin.register(EndSpec)
class EndSpecAdmin(admin.ModelAdmin):
    list_display = ("reference", "end_type", "diameter_mm", "designation", "sheet", "pieces_per_sheet_cal",
                    "layout", "joint_compound_g_per_pc", "source")
    list_filter = ("end_type", "layout", "source")
    filter_horizontal = ("end_coatings",)
    search_fields = ("reference", "designation")


@admin.register(MaterialRate)
class MaterialRateAdmin(ValidationSafeAdmin, admin.ModelAdmin):
    list_display = ("code", "category", "designation", "rate_value", "rate_unit", "unit_price", "currency",
                    "effective_from", "effective_to", "status")
    list_filter = ("category", "status", "currency")
    search_fields = ("code", "designation")
    date_hierarchy = "effective_from"


@admin.register(PSFCode)
class PSFCodeAdmin(ValidationSafeAdmin, admin.ModelAdmin):
    list_display = ("code", "family", "sheet", "nature", "ref_type", "cut_code", "phase", "execution", "description")
    list_filter = ("family", "nature", "ref_type")
    search_fields = ("code", "description")
    readonly_fields = ("code",)


@admin.register(MachineSpec)
class MachineSpecAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "vendor", "role", "source_document", "source_date")


@admin.register(MachineRateProfile)
class MachineRateProfileAdmin(ValidationSafeAdmin, admin.ModelAdmin):
    list_display = ("machine", "label", "max_sheets_per_hour", "strokes_per_min", "strokes_per_sheet_mode",
                    "strokes_per_sheet", "line_speed_m_min", "source", "is_default", "is_active")
    list_filter = ("machine", "source", "is_active")
