"""Puertos que necesita el modulo de emergencias, ademas de sus repositorios.

ICanalAlertas usa el gateway de WhatsApp y marca cada alerta como prioritaria,
para que salga antes que cualquier respuesta que este en la cola.
IConexionWhatsApp vincula el numero de la plataforma.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from atalaya.domain.emergencias.motor import Lectura
from atalaya.domain.emergencias.riesgo import EventoRiesgo
from atalaya.domain.shared.identificadores import IdPublico


@dataclass(frozen=True, slots=True)
class EstadoConexion:
    conectado: bool
    codigo_vinculacion: str | None = None
    # Texto del QR que muestra WhatsApp mientras espera; el navegador lo dibuja.
    qr: str | None = None
    # Numero vinculado (solo digitos) cuando hay conexion.
    numero: str | None = None


class IConexionWhatsApp(Protocol):
    """Vinculacion del numero de la plataforma.

    Lanza ServicioNoDisponible si el gateway no responde.
    """

    def estado(self) -> EstadoConexion: ...

    def solicitar_vinculacion(self, telefono: str) -> str | None:
        """Devuelve el codigo que se escribe en WhatsApp, o None si el gateway aun lo
        esta generando (aparece luego en estado). Lanza EstadoInvalido si ya hay un
        numero conectado."""
        ...

    def cerrar_sesion(self) -> None: ...


class ICanalAlertas(Protocol):
    def enviar(self, envio_id: IdPublico, telefono: str, texto: str) -> bool:
        """True si el canal lo acepto. Lanza ServicioNoDisponible si no responde."""
        ...


@dataclass(frozen=True, slots=True)
class PuntoLectura:
    """Una lectura o el promedio de una cubeta. None si el sensor no lo reporta."""

    instante: datetime
    rot_x: float | None = None
    rot_y: float | None = None
    delta_incl: float | None = None
    suelo: float | None = None
    gota: float | None = None
    temperatura: float | None = None
    humedad_aire: float | None = None
    muestras: int = 1


@dataclass(frozen=True, slots=True)
class ResumenAlerta:
    evento_id: int
    zona: str | None
    plantilla: str
    total: int
    en_cola: int
    enviados: int
    entregados: int
    fallidos: int
    ultima: datetime | None


class IFuenteLecturas(Protocol):
    """Lecturas de los sensores (lecturas_sensores en Supabase). Solo lectura.

    Lanza ServicioNoDisponible si la fuente no responde o no esta configurada.
    """

    def nuevas(self, despues_de: int | None, desde: datetime, limite: int) -> Sequence[Lectura]:
        """En orden de id. Sin cursor, las creadas desde 'desde'."""
        ...

    def ultima(self, nodo_id: str) -> datetime | None: ...

    def serie(self, nodo_id: str, desde: datetime, cubeta_segundos: int) -> Sequence[PuntoLectura]:
        """Promedios por cubeta para las graficas."""
        ...


class IConsultasMonitoreo(Protocol):
    """Lo que muestra el dashboard: series de lecturas, eventos y alertas enviadas."""

    def lecturas(
        self, nodo_id: str, desde: datetime, cubeta_segundos: int
    ) -> Sequence[PuntoLectura]: ...

    def eventos(self, limite: int) -> Sequence[EventoRiesgo]: ...

    def resumen_alertas(self, limite: int) -> Sequence[ResumenAlerta]: ...
