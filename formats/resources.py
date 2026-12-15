from import_export import fields, resources
from import_export.widgets import ForeignKeyWidget

from django.contrib.auth import get_user_model

from catalog.models import EndSpec, MachineRateProfile, MachineSpec, MaterialRate, SteelSheet

from .models import CalibrationRecord, CanFormat, FormatConsumable, RoutingStep, SupplierConfirmation

User = get_user_model()


def _format_field():
    """A format is identified by `code` + `version`: referenced by its primary key in child files."""
    return fields.Field(column_name="can_format", attribute="can_format",
                        widget=ForeignKeyWidget(CanFormat, "pk"))


class CanFormatResource(resources.ModelResource):
    sheet = fields.Field(column_name="sheet", attribute="sheet", widget=ForeignKeyWidget(SteelSheet, "code"))
    bottom_end = fields.Field(column_name="bottom_end", attribute="bottom_end",
                              widget=ForeignKeyWidget(EndSpec, "reference"))
    top_lid = fields.Field(column_name="top_lid", attribute="top_lid",
                           widget=ForeignKeyWidget(EndSpec, "reference"))
    created_by = fields.Field(column_name="created_by", attribute="created_by",
                              widget=ForeignKeyWidget(User, "username"))
    yield_confirmed_by = fields.Field(column_name="yield_confirmed_by", attribute="yield_confirmed_by",
                                      widget=ForeignKeyWidget(User, "username"))

    class Meta:
        model = CanFormat
        import_id_fields = ("code", "version")
        exclude = ("id", "previous_version", "created_at")


class FormatConsumableResource(resources.ModelResource):
    can_format = _format_field()
    material = fields.Field(column_name="material", attribute="material",
                            widget=ForeignKeyWidget(MaterialRate, "pk"))

    class Meta:
        model = FormatConsumable
        import_id_fields = ("can_format", "material")
        exclude = ("id",)


class CalibrationRecordResource(resources.ModelResource):
    can_format = _format_field()

    class Meta:
        model = CalibrationRecord
        import_id_fields = ("can_format",)
        exclude = ("id", "differences", "last_run_at", "result")     # written by the calibration run


class RoutingStepResource(resources.ModelResource):
    can_format = _format_field()
    machine = fields.Field(column_name="machine", attribute="machine",
                           widget=ForeignKeyWidget(MachineSpec, "code"))
    rate_profile = fields.Field(column_name="rate_profile", attribute="rate_profile",
                                widget=ForeignKeyWidget(MachineRateProfile, "pk"))

    class Meta:
        model = RoutingStep
        import_id_fields = ("can_format", "seq")
        exclude = ("id",)


class SupplierConfirmationResource(resources.ModelResource):
    can_format = _format_field()
    machine = fields.Field(column_name="machine", attribute="machine",
                           widget=ForeignKeyWidget(MachineSpec, "code"))
    recorded_by = fields.Field(column_name="recorded_by", attribute="recorded_by",
                               widget=ForeignKeyWidget(User, "username"))

    class Meta:
        model = SupplierConfirmation
        import_id_fields = ("can_format", "machine")
        exclude = ("id",)
