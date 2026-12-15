from django.contrib import admin
from import_export.admin import ImportExportModelAdmin

from core.admin_utils import ValidationSafeAdmin

from . import utils
from .models import (CalibrationRecord, CanFormat, FormatConsumable, RoutingStep, SupplierConfirmation)
from .resources import (CalibrationRecordResource, CanFormatResource, FormatConsumableResource,
                        RoutingStepResource, SupplierConfirmationResource)


class ConsumableInline(admin.TabularInline):
    model = FormatConsumable
    extra = 0


class RoutingInline(admin.TabularInline):
    model = RoutingStep
    extra = 0
    max_num = 7


class ConfirmationInline(admin.TabularInline):
    model = SupplierConfirmation
    extra = 0


class CalibrationInline(admin.StackedInline):
    model = CalibrationRecord
    extra = 0
    readonly_fields = ("differences", "last_run_at", "result")


@admin.register(CanFormat)
class CanFormatAdmin(ValidationSafeAdmin, ImportExportModelAdmin):
    resource_classes = [CanFormatResource]
    list_display = ("code", "version", "diameter_mm", "height_mm", "sheet", "status", "created_at")
    list_filter = ("status", "consumable_mode")
    search_fields = ("code", "designation")
    inlines = [ConsumableInline, RoutingInline, ConfirmationInline, CalibrationInline]
    actions = ["run_calibration", "release", "archive", "reactivate"]
    readonly_fields = ("version", "previous_version", "created_at")

    def save_model(self, request, obj, form, change):
        # Administrators (superusers) may change the status of an archived format.
        obj._admin_override = request.user.is_superuser
        super().save_model(request, obj, form, change)

    @admin.action(description="Run the calibration check")
    def run_calibration(self, request, queryset):
        for fmt in queryset:
            if hasattr(fmt, "calibration"):
                record = utils.run_calibration(fmt, request.user)
                self.message_user(request, f"{fmt}: {record.result}")
            else:
                self.message_user(request, f"{fmt}: no calibration record.", level="warning")

    @admin.action(description="Release the selected formats")
    def release(self, request, queryset):
        from django.core.exceptions import ValidationError
        for fmt in queryset:
            try:
                utils.release_format(fmt, request.user)
                self.message_user(request, f"{fmt} released.")
            except ValidationError as exc:
                self.message_user(request, f"{fmt}: {' '.join(exc.messages)}", level="error")

    @admin.action(description="Archive the selected formats")
    def archive(self, request, queryset):
        for fmt in queryset:
            fmt.status = CanFormat.Status.ARCHIVED
            fmt.save()

    @admin.action(description="Reactivate the selected archived formats (back to draft)")
    def reactivate(self, request, queryset):
        if not request.user.is_superuser:
            self.message_user(request, "Only an administrator can reactivate a format.", level="error")
            return
        for fmt in queryset.filter(status=CanFormat.Status.ARCHIVED):
            fmt.status = CanFormat.Status.DRAFT
            fmt._admin_override = True
            fmt.save()
            self.message_user(request, f"{fmt} reactivated as draft.")


@admin.register(CalibrationRecord)
class CalibrationRecordAdmin(ImportExportModelAdmin):
    resource_classes = [CalibrationRecordResource]
    list_display = ("can_format", "reference_quantity", "result", "last_run_at")
    list_filter = ("result",)
    readonly_fields = ("differences", "last_run_at", "result")


@admin.register(FormatConsumable)
class FormatConsumableAdmin(ValidationSafeAdmin, ImportExportModelAdmin):
    resource_classes = [FormatConsumableResource]
    list_display = ("can_format", "material", "rate_per_can", "source")
    list_filter = ("source",)
    search_fields = ("can_format__code", "material__code")


@admin.register(RoutingStep)
class RoutingStepAdmin(ValidationSafeAdmin, ImportExportModelAdmin):
    resource_classes = [RoutingStepResource]
    list_display = ("can_format", "seq", "stage", "machine", "rate_profile")
    list_filter = ("stage",)
    search_fields = ("can_format__code",)


@admin.register(SupplierConfirmation)
class SupplierConfirmationAdmin(ValidationSafeAdmin, ImportExportModelAdmin):
    resource_classes = [SupplierConfirmationResource]
    list_display = ("can_format", "machine", "reference", "confirmed_on", "recorded_by")
    search_fields = ("can_format__code", "reference")
