"""Canal de alertas de emergencia sobre el gateway de WhatsApp.

El mensaje viaja con prioridad: el gateway lo pone delante de cualquier
respuesta (ALTA, BAJA) que todavia este en su cola.
"""

import logging

import requests
from django.conf import settings

from atalaya.application.emergencias.puertos import EstadoConexion
from atalaya.domain.shared.errores import EstadoInvalido, ServicioNoDisponible
from atalaya.domain.shared.identificadores import IdPublico

logger = logging.getLogger(__name__)


class CanalAlertasWhatsApp:
    def __init__(self, timeout: int = 15) -> None:
        self._timeout = timeout

    def enviar(self, envio_id: IdPublico, telefono: str, texto: str) -> bool:
        url = f"{str(settings.WHATSAPP_API_URL).rstrip('/')}/api/send"
        cuerpo = {
            "number": telefono,
            "message": texto,
            "envio_id": str(envio_id),
            "prioridad": True,
        }
        try:
            respuesta = requests.post(url, json=cuerpo, timeout=self._timeout)
        except requests.RequestException as error:
            raise ServicioNoDisponible("WhatsApp no está disponible.") from error
        if respuesta.status_code in (400, 422):
            return False
        if not respuesta.ok:
            raise ServicioNoDisponible(f"WhatsApp respondió {respuesta.status_code}.")
        return True


class CanalAlertasFalso:
    """Perfil ci: acepta todo y no envia nada."""

    def __init__(self) -> None:
        self.enviados: list[tuple[IdPublico, str, str]] = []

    def enviar(self, envio_id: IdPublico, telefono: str, texto: str) -> bool:
        self.enviados.append((envio_id, telefono, texto))
        logger.info("Alerta simulada %s.", envio_id)
        return True


class ConexionFalsa:
    """En el perfil ci el canal falso siempre esta conectado."""

    def estado(self) -> EstadoConexion:
        return EstadoConexion(conectado=True)

    def solicitar_vinculacion(self, telefono: str) -> str | None:
        raise EstadoInvalido("Ya hay un número conectado.")

    def cerrar_sesion(self) -> None:
        logger.info("Canal falso: cierre de sesión ignorado.")
