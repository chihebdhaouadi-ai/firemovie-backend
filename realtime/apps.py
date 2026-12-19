from django.apps import AppConfig


class RealtimeConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'realtime'

    def ready(self):
        # Hooks the write paths of the other apps to broadcasts.
        from . import signals  # noqa: F401
