"""Estado de cada nodo y la regla del node-monitor: un nodo mudo tambien es una alerta."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from atalaya.domain.emergencias.riesgo import Nivel
from atalaya.domain.shared.errores import DatosInvalidos


@dataclass(frozen=True, slots=True)
class EstadoNodo:
    nodo_id: str
    zona: str
    nombre: str | None = None
    tipo: str | None = None
    lat: float | None = None
    lon: float | None = None
    punto_seguro: str | None = None
    ruta: str | None = None
    ultima_lectura: datetime | None = None
    nivel: Nivel = Nivel.NORMAL
    ultimo_offline: datetime | None = None

    def en_linea(self, ahora: datetime, umbral: timedelta) -> bool:
        return self.ultima_lectura is not None and ahora - self.ultima_lectura <= umbral

    def requiere_aviso_offline(self, ahora: datetime, umbral: timedelta) -> bool:
        """Se avisa una sola vez por silencio: si ya hubo aviso despues de la ultima
        lectura, no se repite hasta que el nodo vuelva y se calle otra vez. Un nodo
        que nunca envio nada todavia no esta instalado: no se avisa."""
        if self.ultima_lectura is None or self.en_linea(ahora, umbral):
            return False
        return self.ultimo_offline is None or self.ultimo_offline < self.ultima_lectura


@dataclass(frozen=True, slots=True)
class DatosNodo:
    """Lo que el staff completa de un nodo: sale en las alertas de su zona."""

    zona: str
    nombre: str | None = None
    punto_seguro: str | None = None
    ruta: str | None = None
    lat: float | None = None
    lon: float | None = None

    def __post_init__(self) -> None:
        if not self.zona.strip() or len(self.zona) > 80:
            raise DatosInvalidos("La zona es obligatoria y tiene hasta 80 caracteres.", "zona")
        if self.nombre and len(self.nombre) > 80:
            raise DatosInvalidos("El nombre tiene hasta 80 caracteres.", "nombre")
        for campo in ("punto_seguro", "ruta"):
            valor = getattr(self, campo)
            if valor and len(valor) > 160:
                raise DatosInvalidos("Usa hasta 160 caracteres.", campo)
        if self.lat is not None and not -90 <= self.lat <= 90:
            raise DatosInvalidos("La latitud va de -90 a 90.", "lat")
        if self.lon is not None and not -180 <= self.lon <= 180:
            raise DatosInvalidos("La longitud va de -180 a 180.", "lon")


class Rango(StrEnum):
    """Ventanas del dashboard. Con mas tiempo se agrupa en cubetas para no traer
    decenas de miles de lecturas (una cada 3 s son 28.800 al dia por nodo)."""

    QUINCE_MINUTOS = "15m"
    UNA_HORA = "1h"
    SEIS_HORAS = "6h"
    UN_DIA = "24h"
    SIETE_DIAS = "7d"

    @classmethod
    def desde(cls, valor: str | None) -> "Rango":
        try:
            return cls(valor or "1h")
        except ValueError as error:
            raise DatosInvalidos("Rango no válido: usa 15m, 1h, 6h, 24h o 7d.", "rango") from error

    @property
    def duracion(self) -> timedelta:
        return {
            Rango.QUINCE_MINUTOS: timedelta(minutes=15),
            Rango.UNA_HORA: timedelta(hours=1),
            Rango.SEIS_HORAS: timedelta(hours=6),
            Rango.UN_DIA: timedelta(days=1),
            Rango.SIETE_DIAS: timedelta(days=7),
        }[self]

    @property
    def cubeta_segundos(self) -> int:
        """Unos 300 puntos por serie en cualquier rango."""
        return max(3, int(self.duracion.total_seconds()) // 300)
