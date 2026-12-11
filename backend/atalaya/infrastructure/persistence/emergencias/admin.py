"""El staff completa aqui la zona, el punto seguro y la ruta de cada nodo."""

from typing import Any

from django.contrib import admin
from django.utils import timezone

from atalaya.infrastructure.persistence.emergencias.models import (
    NodoMonitoreado,
    SuscriptorModelo,
)


@admin.register(NodoMonitoreado)
class NodoAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("nodo_id", "zona", "nombre", "punto_seguro")
    search_fields = ("nodo_id", "zona", "nombre")
    exclude = ("creado",)

    def save_model(self, request: Any, obj: NodoMonitoreado, form: Any, change: bool) -> None:
        if not change:
            obj.creado = timezone.now()
        super().save_model(request, obj, form, change)


@admin.register(SuscriptorModelo)
class SuscriptorAdmin(admin.ModelAdmin):  # type: ignore[type-arg]
    list_display = ("telefono", "zona", "rol", "nombre", "activo")
    list_filter = ("zona", "rol", "activo")
    search_fields = ("telefono", "nombre")
    readonly_fields = ("creado",)

    # Las altas entran por WhatsApp (ALTA) o por el panel de Alertas de emergencia.
    def has_add_permission(self, request: Any) -> bool:
        return False
