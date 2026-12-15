from django.contrib import admin
from import_export.admin import ExportMixin, ImportExportModelAdmin

from .models import AuditLog, CompanyInformation, DocumentSequence, SystemSetting
from .resources import (AuditLogResource, CompanyInformationResource, DocumentSequenceResource,
                        SystemSettingResource)


@admin.register(CompanyInformation)
class CompanyInformationAdmin(ImportExportModelAdmin):
    resource_classes = [CompanyInformationResource]
    fieldsets = (
        ("Identity", {"fields": ("name", "legal_form", "activity", "department_name", "logo")}),
        ("Address and contact", {"fields": ("address", "postal_code", "city", "state_region", "country",
                                            "phone", "fax", "email", "website")}),
        ("Fiscal and legal", {"fields": ("nif", "nis", "rc_number", "article_imposition", "tva_number",
                                         "tva_rate", "share_capital", "currency")}),
        ("Bank", {"fields": ("bank_name", "bank_account")}),
    )

    def has_add_permission(self, request):
        return not CompanyInformation.objects.exists()      # singleton

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(SystemSetting)
class SystemSettingAdmin(ImportExportModelAdmin):
    resource_classes = [SystemSettingResource]
    list_display = ("key", "value", "description", "updated_at")
    search_fields = ("key",)


@admin.register(DocumentSequence)
class DocumentSequenceAdmin(ExportMixin, admin.ModelAdmin):
    resource_classes = [DocumentSequenceResource]
    list_display = ("prefix", "year", "last_number")
    readonly_fields = ("prefix", "year", "last_number")

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AuditLog)
class AuditLogAdmin(ExportMixin, admin.ModelAdmin):
    resource_classes = [AuditLogResource]
    """Read-only: audit rows are never edited or deleted (rule 13.5.2)."""
    list_display = ("timestamp", "user", "action_type", "module", "entity_type", "entity_reference")
    list_filter = ("action_type", "module", "entity_type")
    search_fields = ("entity_reference", "user__username")
    date_hierarchy = "timestamp"
    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
