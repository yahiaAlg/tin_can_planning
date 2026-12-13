from django.apps import AppConfig


class FormatsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "formats"
    verbose_name = "Formats de boîtes"

    def ready(self):
        from . import signals  # noqa: F401
