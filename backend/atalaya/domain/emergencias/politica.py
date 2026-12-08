"""Cuando se avisa y a quien: las reglas contra el spam del archivo 05.

- Solo se avisa cuando el nivel cambia, nunca en cada lectura.
- Una escalada a PELIGRO sale siempre, aunque corra el tiempo de espera.
- Lo demas espera un tiempo minimo por zona y plantilla antes de repetirse.
- Primero autoridades y luego ciudadanos; nodo_offline solo a autoridades.
- Un evento viejo ya no se avisa: avisar tarde confunde mas de lo que ayuda.
- fin_alerta sale cuando el nivel vuelve a 0. La estabilidad la garantiza el
  motor de Carlos (pasa a Normal solo tras N minutos estables).
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from atalaya.domain.emergencias.riesgo import EventoRiesgo, Nivel, TipoEvento
from atalaya.domain.shared.errores import DatosInvalidos


class Plantilla(StrEnum):
    PRECAUCION = "precaucion"
    PELIGRO = "peligro"
    NODO_OFFLINE = "nodo_offline"
    FIN_ALERTA = "fin_alerta"


class Rol(StrEnum):
    CIUDADANO = "ciudadano"
    AUTORIDAD = "autoridad"


TODOS = (Rol.AUTORIDAD, Rol.CIUDADANO)
SOLO_AUTORIDADES = (Rol.AUTORIDAD,)


@dataclass(frozen=True, slots=True)
class Decision:
    enviar: bool
    motivo: str
    plantilla: Plantilla | None = None
    audiencias: tuple[Rol, ...] = field(default=())

    @classmethod
    def omitir(cls, motivo: str) -> "Decision":
        return cls(False, motivo)


@dataclass(frozen=True, slots=True)
class PoliticaAlertas:
    espera_minutos: int = 15
    antiguedad_maxima_minutos: int = 30

    def __post_init__(self) -> None:
        if self.espera_minutos < 0 or self.antiguedad_maxima_minutos < 1:
            raise DatosInvalidos("Los tiempos de la política no son válidos.", "politica")

    def plantilla_para(self, evento: EventoRiesgo) -> Plantilla | None:
        if evento.tipo is TipoEvento.NODO_OFFLINE:
            return Plantilla.NODO_OFFLINE
        if evento.nivel is Nivel.PELIGRO:
            return Plantilla.PELIGRO
        if evento.nivel is Nivel.PRECAUCION:
            return Plantilla.PRECAUCION
        # Nivel 0: solo es noticia si antes habia riesgo.
        if evento.nivel_anterior is not None and evento.nivel_anterior > Nivel.NORMAL:
            return Plantilla.FIN_ALERTA
        return None

    def decidir(
        self, evento: EventoRiesgo, ultima_misma_plantilla: datetime | None, ahora: datetime
    ) -> Decision:
        """ultima_misma_plantilla: cuando se aviso por ultima vez esa plantilla en la zona."""
        if ahora - evento.creado > timedelta(minutes=self.antiguedad_maxima_minutos):
            return Decision.omitir("El evento es demasiado antiguo para avisar.")
        if evento.tipo is not TipoEvento.NODO_OFFLINE and not evento.cambio_de_nivel:
            return Decision.omitir("El nivel no cambió.")
        plantilla = self.plantilla_para(evento)
        if plantilla is None:
            return Decision.omitir("Sin riesgo que comunicar.")
        audiencias = SOLO_AUTORIDADES if plantilla is Plantilla.NODO_OFFLINE else TODOS
        escalada_a_peligro = plantilla is Plantilla.PELIGRO and evento.es_escalada
        en_espera = ultima_misma_plantilla is not None and ahora - ultima_misma_plantilla < (
            timedelta(minutes=self.espera_minutos)
        )
        if en_espera and not escalada_a_peligro:
            return Decision.omitir("Ya se avisó hace poco en esta zona.")
        return Decision(True, "Se avisa.", plantilla, audiencias)
