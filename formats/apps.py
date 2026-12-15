from django.utils.translation import gettext_lazy
from django.apps import AppConfig


class FormatsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "formats"
    verbose_name = gettext_lazy("Formats de boîtes")

    def ready(self):
        from . import signals  # noqa: F401
