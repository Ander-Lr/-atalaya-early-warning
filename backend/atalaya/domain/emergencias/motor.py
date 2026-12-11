"""Motor de riesgo: de las lecturas del nodo a los cambios de nivel.

Cada lectura de lecturas_sensores ya trae el diagnostico del modelo de IA del
nodo (nivel_riesgo_ia y confianza_ia) y las alertas por umbral que calcula el
mismo programa. Aqui se combinan y se decide cuando cambia el nivel de un nodo:

- Se toma el mayor nivel entre las reglas fisicas y la IA (si confia lo suficiente).
- Subir exige LECTURAS_PARA_SUBIR lecturas seguidas: una lectura suelta no alarma.
- Bajar exige LECTURAS_PARA_BAJAR lecturas seguidas por debajo del nivel actual.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from atalaya.domain.emergencias.riesgo import Fuente, Nivel, TipoEvento

INCLINACION_PELIGRO = 25.0
INCLINACION_PRECAUCION = 12.0
SUELO_SATURADO = 80.0
SUELO_HUMEDO = 65.0
LLUVIA_FUERTE = 60.0
CONFIANZA_MINIMA_IA = 60.0
LECTURAS_PARA_SUBIR = 2
LECTURAS_PARA_BAJAR = 5


@dataclass(frozen=True, slots=True)
class Lectura:
    """Una fila de lecturas_sensores con lo que usa el motor."""

    id: int
    creado: datetime
    nodo_id: str
    rot_x: float | None = None
    rot_y: float | None = None
    suelo: float | None = None
    gota: float | None = None
    alerta_deslizamiento: bool = False
    alerta_inundacion: bool = False
    nivel_ia: int | None = None
    confianza_ia: float | None = None
    diagnostico_ia: str | None = None

    @property
    def inclinacion(self) -> float:
        return max(abs(self.rot_x or 0.0), abs(self.rot_y or 0.0))


@dataclass(frozen=True, slots=True)
class Evaluacion:
    nivel: Nivel
    tipo: TipoEvento
    motivo: str
    fuente: Fuente


def _por_reglas(lectura: Lectura) -> Evaluacion:
    rot, suelo, gota = lectura.inclinacion, lectura.suelo or 0.0, lectura.gota or 0.0
    desl, inun = TipoEvento.DESLIZAMIENTO, TipoEvento.INUNDACION
    if lectura.alerta_deslizamiento or rot > INCLINACION_PELIGRO:
        return Evaluacion(Nivel.PELIGRO, desl, f"inclinación {rot:.0f}° supera 25°", Fuente.REGLAS)
    if lectura.alerta_inundacion or (suelo > SUELO_SATURADO and gota > LLUVIA_FUERTE):
        motivo = f"suelo {suelo:.0f}% y lluvia {gota:.0f}%"
        return Evaluacion(Nivel.PELIGRO, inun, motivo, Fuente.REGLAS)
    if rot > INCLINACION_PRECAUCION:
        motivo = f"inclinación {rot:.0f}° supera 12°"
        return Evaluacion(Nivel.PRECAUCION, desl, motivo, Fuente.REGLAS)
    if suelo > SUELO_HUMEDO:
        motivo = f"suelo {suelo:.0f}% supera 65%"
        return Evaluacion(Nivel.PRECAUCION, inun, motivo, Fuente.REGLAS)
    return Evaluacion(Nivel.NORMAL, desl, "lecturas estables", Fuente.REGLAS)


def _nivel_ia(lectura: Lectura) -> Nivel:
    if lectura.nivel_ia is None or (lectura.confianza_ia or 0.0) < CONFIANZA_MINIMA_IA:
        return Nivel.NORMAL
    return Nivel(min(max(lectura.nivel_ia, 0), 2))


def evaluar(lectura: Lectura) -> Evaluacion:
    """Nivel de una sola lectura: el mayor entre las reglas y la IA."""
    reglas = _por_reglas(lectura)
    ia = _nivel_ia(lectura)
    if ia <= reglas.nivel:
        return reglas
    suelo = lectura.suelo or 0.0
    tipo = TipoEvento.INUNDACION if suelo > SUELO_HUMEDO else TipoEvento.DESLIZAMIENTO
    diagnostico = (lectura.diagnostico_ia or "").strip() or "riesgo detectado por la IA"
    motivo = f"IA: {diagnostico} ({lectura.confianza_ia or 0:.0f}% de confianza)"
    return Evaluacion(ia, tipo, motivo[:200], Fuente.MODELO)


def decidir_cambio(actual: Nivel, recientes: Sequence[Evaluacion]) -> Evaluacion | None:
    """Con las evaluaciones mas recientes de un nodo (la ultima al final), devuelve
    la evaluacion del nuevo nivel si el nivel cambia, o None si se mantiene."""
    if len(recientes) >= LECTURAS_PARA_SUBIR:
        ultimas = recientes[-LECTURAS_PARA_SUBIR:]
        confirmado = min(e.nivel for e in ultimas)
        if confirmado > actual:
            return next(e for e in reversed(ultimas) if e.nivel == confirmado)
    if len(recientes) >= LECTURAS_PARA_BAJAR:
        ultimas = recientes[-LECTURAS_PARA_BAJAR:]
        techo = max(e.nivel for e in ultimas)
        if techo < actual:
            return next(e for e in reversed(ultimas) if e.nivel == techo)
    return None
