from django.contrib import admin

from core.admin_utils import ReadOnlyInline, ValidationSafeAdmin

from .models import BOMLine, LineCheck, LossBreakdown, OrderApproval, PrintSpec, ProductionOrder


class BOMLineInline(ReadOnlyInline, admin.TabularInline):
    model = BOMLine
    fields = ("line_no", "code", "designation", "theoretical_qty", "loss_qty", "total_qty", "unit",
              "unit_price", "amount")


class LossInline(ReadOnlyInline, admin.TabularInline):
    model = LossBreakdown
    fields = ("part", "pieces_per_sheet", "n_geo", "n_cal", "calibration_flag", "net_kg", "seam_kg",
              "skeleton_kg", "margin_kg", "trim_kg")


class LineCheckInline(ReadOnlyInline, admin.TabularInline):
    model = LineCheck
    fields = ("machine", "check_code", "result", "hours", "supplier_confirmation")


class ApprovalInline(admin.TabularInline):
    model = OrderApproval
    extra = 0
    fields = ("requested_by", "approved_by", "decision", "comment", "decided_at")
    readonly_fields = ("requested_by", "approved_by", "decided_at")


@admin.register(PrintSpec)
class PrintSpecAdmin(admin.ModelAdmin):
    list_display = ("reference", "customer", "artwork_ref", "ink_count", "has_overprint")
    search_fields = ("reference", "customer", "artwork_ref")


@admin.register(ProductionOrder)
class ProductionOrderAdmin(ValidationSafeAdmin, admin.ModelAdmin):
    list_display = ("reference", "can_format", "format_version", "quantity", "scrap_tolerance_pct",
                    "rounding_mode", "status", "created_by", "created_at")
    list_filter = ("status", "rounding_mode", "nesting_layout")
    search_fields = ("reference", "can_format__code")
    date_hierarchy = "created_at"
    readonly_fields = ("reference", "format_version", "frozen_inputs", "frozen_results", "rate_versions",
                       "created_at", "issued_at")
    inlines = [BOMLineInline, LossInline, LineCheckInline, ApprovalInline]

    def has_delete_permission(self, request, obj=None):
        return obj is None or obj.issued_at is None


@admin.register(OrderApproval)
class OrderApprovalAdmin(ValidationSafeAdmin, admin.ModelAdmin):
    list_display = ("production_order", "requested_by", "approved_by", "decision", "decided_at")
    list_filter = ("decision",)
