from import_export import fields, resources
from import_export.widgets import ForeignKeyWidget, ManyToManyWidget

from .models import (EndSpec, MachineRateProfile, MachineSpec, MaterialRate, PSFCode, ReferenceValue,
                     SteelSheet)


class ReferenceValueResource(resources.ModelResource):
    class Meta:
        model = ReferenceValue
        import_id_fields = ("id",)


class SteelSheetResource(resources.ModelResource):
    class Meta:
        model = SteelSheet
        import_id_fields = ("code",)
        exclude = ("id", "mass_kg")          # mass_kg is computed on save


class MaterialRateResource(resources.ModelResource):
    class Meta:
        model = MaterialRate
        import_id_fields = ("code", "effective_from")
        exclude = ("id",)


class EndSpecResource(resources.ModelResource):
    sheet = fields.Field(column_name="sheet", attribute="sheet", widget=ForeignKeyWidget(SteelSheet, "code"))
    end_coatings = fields.Field(column_name="end_coatings", attribute="end_coatings",
                                widget=ManyToManyWidget(MaterialRate, field="pk", separator=","))

    class Meta:
        model = EndSpec
        import_id_fields = ("reference",)
        exclude = ("id",)


class PSFCodeResource(resources.ModelResource):
    sheet = fields.Field(column_name="sheet", attribute="sheet", widget=ForeignKeyWidget(SteelSheet, "code"))

    class Meta:
        model = PSFCode
        import_id_fields = ("id",)
        exclude = ("code",)                  # generated from the other fields on save


class MachineSpecResource(resources.ModelResource):
    class Meta:
        model = MachineSpec
        import_id_fields = ("code",)
        exclude = ("id",)


class MachineRateProfileResource(resources.ModelResource):
    machine = fields.Field(column_name="machine", attribute="machine",
                           widget=ForeignKeyWidget(MachineSpec, "code"))

    class Meta:
        model = MachineRateProfile
        import_id_fields = ("machine", "label")
        exclude = ("id",)
