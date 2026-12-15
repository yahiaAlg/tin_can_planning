from import_export import fields, resources
from import_export.widgets import ForeignKeyWidget

from django.contrib.auth import get_user_model

from .models import AuditLog, CompanyInformation, DocumentSequence, SystemSetting


class CompanyInformationResource(resources.ModelResource):
    class Meta:
        model = CompanyInformation
        exclude = ("logo",)


class SystemSettingResource(resources.ModelResource):
    class Meta:
        model = SystemSetting
        import_id_fields = ("key",)
        fields = ("key", "value", "description")
        export_order = fields


class DocumentSequenceResource(resources.ModelResource):
    class Meta:
        model = DocumentSequence
        import_id_fields = ("prefix", "year")
        fields = ("prefix", "year", "last_number")
        export_order = fields


class AuditLogResource(resources.ModelResource):
    """Export only (rows are immutable)."""
    user = fields.Field(column_name="user", attribute="user",
                        widget=ForeignKeyWidget(get_user_model(), "username"))

    class Meta:
        model = AuditLog
        fields = ("id", "timestamp", "user", "action_type", "module", "entity_type", "entity_id",
                  "entity_reference", "detail_json")
        export_order = fields
