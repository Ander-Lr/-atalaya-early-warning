from django.apps import AppConfig


class EmergenciasConfig(AppConfig):
    name = "atalaya.infrastructure.persistence.emergencias"
    label = "emergencias"
    verbose_name = "Alerta temprana"
    default_auto_field = "django.db.models.BigAutoField"
