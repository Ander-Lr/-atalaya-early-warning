"""Webhooks del gateway de WhatsApp: /api/v1/webhooks/whatsapp/...

No usan JWT: se autentican con la firma HMAC de cada aviso. Una firma
invalida responde 401 en problem+json. Repetir un aviso no cambia nada.

Todos los avisos van al modulo de emergencias: ALTA y BAJA de los vecinos,
y el estado de cada alerta enviada.
"""

import logging
from collections.abc import Callable
from typing import Any

from django.conf import settings
from django.core.cache import cache
from rest_framework import serializers
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from atalaya.domain.shared.errores import ErrorDominio, NoAutenticado
from atalaya.domain.shared.identificadores import id_publico
from atalaya.infrastructure.composition.emergencias import contenedor_emergencias as emergencias
from atalaya.infrastructure.composition.root import contenedor
from atalaya.interfaces.http.shared.vistas import VistaApi, validar
from atalaya.interfaces.http.webhooks import firma

ACUSES = ["enviado", "entregado", "leido"]
# El gateway puede repetir un aviso si no recibio respuesta: se recuerda una hora.
RECUERDO_ENTRANTES_SEGUNDOS = 3600
logger = logging.getLogger(__name__)


def _emergencias(accion: Callable[[], int | None]) -> int:
    """Si Supabase falla, el webhook igual responde bien: el gateway no debe
    reintentar por eso."""
    if not emergencias.configurado:
        return 0
    try:
        return int(accion() or 0)
    except ErrorDominio as error:
        logger.warning("Emergencias no pudo procesar el aviso: %s", error.codigo)
        return 0


def _primera_vez(id_externo: str | None) -> bool:
    """Sin id no se puede saber si es repetido: se atiende."""
    if not id_externo:
        return True
    return bool(
        cache.add(f"atalaya:whatsapp:entrante:{id_externo}", 1, RECUERDO_ENTRANTES_SEGUNDOS)
    )


class Entrante(serializers.Serializer):
    id = serializers.CharField(max_length=200, required=False, allow_null=True, default=None)
    telefono = serializers.CharField(max_length=50)
    texto = serializers.CharField(max_length=4096, trim_whitespace=False)


class Acuse(serializers.Serializer):
    id_externo = serializers.CharField(max_length=200)
    estado = serializers.ChoiceField(choices=ACUSES)


class Resultado(serializers.Serializer):
    envio_id = serializers.CharField(max_length=36, required=False, allow_null=True, default=None)
    telefono = serializers.CharField(max_length=50)
    estado = serializers.ChoiceField(choices=["enviado", "fallido"])
    id_externo = serializers.CharField(
        max_length=200, required=False, allow_null=True, allow_blank=True, default=None
    )
    error = serializers.CharField(
        max_length=2000, required=False, allow_null=True, allow_blank=True, default=None
    )


class VistaWebhook(VistaApi):
    authentication_classes: list[Any] = []
    permission_classes = [AllowAny]
    throttle_classes: list[Any] = []

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        try:
            firma.verificar(
                request.body,
                request.headers.get(firma.CABECERA_TIEMPO),
                request.headers.get(firma.CABECERA_FIRMA),
                settings.WHATSAPP_WEBHOOK_TOKEN,
                contenedor.reloj().ahora().timestamp(),
            )
        except firma.FirmaInvalida as error:
            raise NoAutenticado(str(error)) from error


class MensajesVista(VistaWebhook):
    """Mensaje recibido: ALTA <zona> o BAJA. Otro texto no hace nada."""

    def post(self, request: Request) -> Response:
        datos = validar(Entrante, request.data)
        repetido = not _primera_vez(datos["id"])
        atendido = 0
        if not repetido:
            atendido = _emergencias(
                lambda: bool(
                    emergencias.atender_comando().ejecutar(datos["telefono"], datos["texto"])
                )
            )
        return Response({"repetido": repetido, "comando": bool(atendido)})


class AcusesVista(VistaWebhook):
    """Entregado o leido. El estado solo avanza."""

    def post(self, request: Request) -> Response:
        datos = validar(Acuse, request.data)
        actualizados = _emergencias(
            lambda: emergencias.registrar_estado().por_acuse(datos["id_externo"], datos["estado"])
        )
        return Response({"actualizados": actualizados})


class ResultadosVista(VistaWebhook):
    """Resultado de un envio. Llega con el envio_id que se mando al gateway."""

    def post(self, request: Request) -> Response:
        datos = validar(Resultado, request.data)
        envio_id = id_publico(datos["envio_id"], "envio_id") if datos["envio_id"] else None
        actualizados = 0
        if envio_id is not None:
            actualizados = _emergencias(
                lambda: emergencias.registrar_estado().por_resultado(
                    envio_id,
                    datos["estado"] == "enviado",
                    datos["id_externo"] or None,
                    datos["error"] or None,
                )
            )
        return Response({"actualizados": actualizados})
