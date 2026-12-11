"""Cliente minimo de la API REST de Supabase (PostgREST) sobre requests.

No se usa supabase-py: requests ya es dependencia del proyecto y PostgREST
basta para leer y escribir las tablas del contrato. Nunca registra la clave.
"""

import logging
from typing import Any

import requests

from atalaya.domain.shared.errores import ServicioNoDisponible

logger = logging.getLogger(__name__)
NO_DISPONIBLE = "Supabase no está disponible."


def url_rest(url: str) -> str:
    """Acepta la Project URL con o sin /rest/v1 al final (Supabase muestra las dos)."""
    base = url.strip().rstrip("/")
    base = base.removesuffix("/rest/v1").rstrip("/")
    return f"{base}/rest/v1"


def _mensaje(estado: int, detalle: str) -> str:
    """Lo que ve la persona: los errores de instalacion dicen como arreglarse."""
    if estado == 404 and "Could not find" in detalle:
        return (
            "Supabase no tiene la tabla lecturas_sensores: revisa que SUPABASE_URL sea el "
            "proyecto donde el programa de IA del nodo guarda las lecturas."
        )
    if estado == 401:
        return "Supabase rechazó la clave: revisa SUPABASE_SERVICE_KEY en backend/.env.supabase."
    return f"Supabase respondió {estado}: {detalle}"


class ClienteSupabase:
    def __init__(self, url: str, clave: str, timeout: int = 10) -> None:
        self._base = url_rest(url)
        self._timeout = timeout
        self._cabeceras = {"apikey": clave, "Content-Type": "application/json"}
        # Las claves nuevas (sb_secret_...) van solo en apikey; las antiguas son JWT.
        if not clave.startswith("sb_"):
            self._cabeceras["Authorization"] = f"Bearer {clave}"

    def _pedir(
        self,
        metodo: str,
        ruta: str,
        filtros: dict[str, str] | None = None,
        cuerpo: Any = None,
        prefer: str | None = None,
    ) -> Any:
        cabeceras = dict(self._cabeceras)
        if prefer:
            cabeceras["Prefer"] = prefer
        try:
            respuesta = requests.request(
                metodo,
                f"{self._base}/{ruta}",
                params=filtros,
                json=cuerpo,
                headers=cabeceras,
                timeout=self._timeout,
            )
        except requests.RequestException as error:
            logger.warning("Supabase no respondió a %s %s.", metodo, ruta)
            raise ServicioNoDisponible(NO_DISPONIBLE) from error
        if not respuesta.ok:
            detalle = _detalle(respuesta)
            logger.error(
                "Supabase respondió %s en %s %s: %s", respuesta.status_code, metodo, ruta, detalle
            )
            raise ServicioNoDisponible(_mensaje(respuesta.status_code, detalle))
        if not respuesta.content:
            return None
        try:
            return respuesta.json()
        except ValueError:
            return None

    def leer(self, tabla: str, filtros: dict[str, str]) -> list[dict[str, Any]]:
        datos = self._pedir("GET", tabla, filtros)
        return datos if isinstance(datos, list) else []

    def insertar(
        self, tabla: str, filas: Any, filtros: dict[str, str] | None = None, prefer: str = ""
    ) -> list[dict[str, Any]]:
        preferencias = ",".join(p for p in (prefer, "return=representation") if p)
        datos = self._pedir("POST", tabla, filtros, filas, preferencias)
        return datos if isinstance(datos, list) else []

    def actualizar(self, tabla: str, filtros: dict[str, str], cambios: dict[str, Any]) -> int:
        datos = self._pedir("PATCH", tabla, filtros, cambios, "return=representation")
        return len(datos) if isinstance(datos, list) else 0

    def borrar(self, tabla: str, filtros: dict[str, str]) -> int:
        datos = self._pedir("DELETE", tabla, filtros, None, "return=representation")
        return len(datos) if isinstance(datos, list) else 0

    def funcion(self, nombre: str, argumentos: dict[str, Any]) -> list[dict[str, Any]]:
        datos = self._pedir("POST", f"rpc/{nombre}", None, argumentos)
        return datos if isinstance(datos, list) else []


def _detalle(respuesta: requests.Response) -> str:
    try:
        cuerpo = respuesta.json()
    except ValueError:
        return respuesta.reason or "sin detalle"
    if isinstance(cuerpo, dict):
        return str(
            cuerpo.get("message") or cuerpo.get("hint") or cuerpo.get("code") or "sin detalle"
        )[:300]
    return "sin detalle"
