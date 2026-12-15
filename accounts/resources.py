from import_export import fields, resources
from import_export.widgets import ForeignKeyWidget

from django.contrib.auth import get_user_model

from .models import UserProfile


class UserProfileResource(resources.ModelResource):
    user = fields.Field(column_name="user", attribute="user",
                        widget=ForeignKeyWidget(get_user_model(), "username"))

    class Meta:
        model = UserProfile
        import_id_fields = ("user",)
        fields = ("user", "role", "is_active")
        export_order = fields
