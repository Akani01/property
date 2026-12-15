from django.apps import AppConfig

class EmailappConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "emailapp"
    verbose_name = "OppoGlobe Email Studio"

    def ready(self):
        from . import signals  # noqa: F401
