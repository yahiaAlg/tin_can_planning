from import_export import fields, resources
from import_export.widgets import ForeignKeyWidget

from django.contrib.auth import get_user_model

from catalog.models import MachineSpec, MachineRateProfile
from formats.models import CanFormat

from .models import BOMLine, LineCheck, LossBreakdown, OrderApproval, PrintSpec, ProductionOrder

User = get_user_model()


def _order_field():
    return fields.Field(column_name="production_order", attribute="production_order",
                        widget=ForeignKeyWidget(ProductionOrder, "reference"))


class PrintSpecResource(resources.ModelResource):
    class Meta:
        model = PrintSpec
        import_id_fields = ("reference",)
        exclude = ("id",)


class ProductionOrderResource(resources.ModelResource):
    """Inputs are importable; frozen/derived data and the generated reference are export only."""
    can_format = fields.Field(column_name="can_format", attribute="can_format",
                              widget=ForeignKeyWidget(CanFormat, "pk"))
    print_spec = fields.Field(column_name="print_spec", attribute="print_spec",
                              widget=ForeignKeyWidget(PrintSpec, "reference"))
    created_by = fields.Field(column_name="created_by", attribute="created_by",
                              widget=ForeignKeyWidget(User, "username"))

    class Meta:
        model = ProductionOrder
        import_id_fields = ("id",)
        skip_unchanged = True
        # reference / format_version are generated, frozen_* / rate_versions / actuals are set by the engine.
        exclude = ("reference", "format_version", "frozen_inputs", "frozen_results", "rate_versions",
                   "actuals", "issued_at", "created_at")


class ProductionOrderExportResource(ProductionOrderResource):
    """Full export, including the generated and frozen columns."""
    class Meta(ProductionOrderResource.Meta):
        exclude = ()


class BOMLineResource(resources.ModelResource):
    production_order = _order_field()

    class Meta:
        model = BOMLine
        import_id_fields = ("production_order", "line_no")
        exclude = ("id",)


class LossBreakdownResource(resources.ModelResource):
    production_order = _order_field()

    class Meta:
        model = LossBreakdown
        import_id_fields = ("production_order", "part")
        exclude = ("id",)


class OrderApprovalResource(resources.ModelResource):
    production_order = _order_field()
    requested_by = fields.Field(column_name="requested_by", attribute="requested_by",
                                widget=ForeignKeyWidget(User, "username"))
    approved_by = fields.Field(column_name="approved_by", attribute="approved_by",
                               widget=ForeignKeyWidget(User, "username"))

    class Meta:
        model = OrderApproval


class LineCheckResource(resources.ModelResource):
    production_order = _order_field()
    machine = fields.Field(column_name="machine", attribute="machine",
                           widget=ForeignKeyWidget(MachineSpec, "code"))
    rate_profile = fields.Field(column_name="rate_profile", attribute="rate_profile",
                                widget=ForeignKeyWidget(MachineRateProfile, "pk"))

    class Meta:
        model = LineCheck
