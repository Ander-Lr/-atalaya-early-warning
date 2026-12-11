"""Vinculacion del numero de WhatsApp sobre el gateway Node.js de backend/whatsapp_api."""

import logging
from typing import Any

import requests
from django.conf import settings

from atalaya.application.emergencias.puertos import EstadoConexion
from atalaya.domain.shared.errores import EstadoInvalido, ServicioNoDisponible

logger = logging.getLogger(__name__)

NO_DISPONIBLE = "WhatsApp no está disponible."


class ConexionWhatsApp:
    @property
    def _url(self) -> str:
        return str(settings.WHATSAPP_API_URL).rstrip("/")

    def _pedir(self, metodo: str, ruta: str, **datos: Any) -> requests.Response:
        try:
            return requests.request(metodo, f"{self._url}{ruta}", timeout=15, **datos)
        except requests.RequestException as error:
            raise ServicioNoDisponible(NO_DISPONIBLE) from error

    def estado(self) -> EstadoConexion:
        datos = _json(self._pedir("GET", "/api/qr"))
        conectado = bool(datos.get("ready"))
        codigo = datos.get("pairing_code") or None
        # Con un codigo pedido, el QR ya no sirve: se muestra uno u otro.
        qr = None if conectado or codigo else (datos.get("qr") or None)
        numero = "".join(c for c in str(datos.get("number") or "") if c.isdigit()) or None
        return EstadoConexion(conectado, codigo, qr, numero if conectado else None)

    def solicitar_vinculacion(self, telefono: str) -> str | None:
        respuesta = self._pedir("POST", "/api/request-pairing", json={"phone": telefono})
        datos = _json(respuesta)
        if respuesta.status_code == 400:
            raise EstadoInvalido(str(datos.get("error") or "No se pudo vincular el número."))
        if not respuesta.ok:
            raise ServicioNoDisponible(_error(respuesta))
        return datos.get("code") or None

    def cerrar_sesion(self) -> None:
        respuesta = self._pedir("POST", "/api/logout")
        if not respuesta.ok:
            raise ServicioNoDisponible(_error(respuesta))


def _json(respuesta: requests.Response) -> dict[str, Any]:
    try:
        datos = respuesta.json()
    except ValueError:
        return {}
    return datos if isinstance(datos, dict) else {}


def _error(respuesta: requests.Response) -> str:
    return str(_json(respuesta).get("error") or f"WhatsApp respondió {respuesta.status_code}.")
