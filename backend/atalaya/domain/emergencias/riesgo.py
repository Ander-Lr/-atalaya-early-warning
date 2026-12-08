"""Eventos de riesgo que publica el motor de Carlos en Supabase (tabla eventos_riesgo).

Atalaya no decide el nivel: lo recibe. Aqui solo se modela lo que llega y se
valida que tenga sentido antes de avisar a nadie.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import IntEnum, StrEnum

from atalaya.domain.shared.errores import DatosInvalidos


class Nivel(IntEnum):
    NORMAL = 0
    PRECAUCION = 1
    PELIGRO = 2

    @classmethod
    def desde(cls, valor: object, campo: str = "nivel") -> "Nivel":
        try:
            return cls(int(str(valor)))
        except ValueError as error:
            raise DatosInvalidos("El nivel debe ser 0, 1 o 2.", campo) from error


class TipoEvento(StrEnum):
    DESLIZAMIENTO = "deslizamiento"
    INUNDACION = "inundacion"
    NODO_OFFLINE = "nodo_offline"

    @classmethod
    def desde(cls, valor: object) -> "TipoEvento":
        try:
            return cls(str(valor))
        except ValueError as error:
            raise DatosInvalidos("Tipo de evento desconocido.", "tipo") from error


class Fuente(StrEnum):
    REGLAS = "reglas"
    MODELO = "modelo"
    PRUEBA = "prueba"
    MONITOR = "monitor"


@dataclass(frozen=True, slots=True)
class EventoRiesgo:
    id: int
    creado: datetime
    nodo_id: str
    zona: str | None
    nivel: Nivel
    nivel_anterior: Nivel | None
    tipo: TipoEvento
    motivo: str | None = None
    fuente: str = Fuente.REGLAS.value
    probabilidad: float | None = None

    @property
    def es_escalada(self) -> bool:
        return self.nivel_anterior is None or self.nivel > self.nivel_anterior

    @property
    def cambio_de_nivel(self) -> bool:
        return self.nivel_anterior is None or self.nivel != self.nivel_anterior


@dataclass(frozen=True, slots=True)
class NuevoEvento:
    """Lo que Atalaya puede escribir en eventos_riesgo: nodo_offline y pruebas."""

    nodo_id: str
    zona: str | None
    nivel: Nivel
    nivel_anterior: Nivel | None
    tipo: TipoEvento
    motivo: str
    fuente: Fuente

    def __post_init__(self) -> None:
        if not self.nodo_id.strip():
            raise DatosInvalidos("Falta el nodo.", "nodo_id")
        if len(self.motivo) > 200:
            raise DatosInvalidos("El motivo no puede superar 200 caracteres.", "motivo")
