"""Motor de riesgo: convierte las lecturas nuevas en eventos de riesgo.

El trabajador de alertas lo llama cada pocos segundos, antes de procesar los
eventos. Lee lecturas_sensores con un cursor por id y guarda una ventana corta
de evaluaciones por nodo para confirmar los cambios (domain/emergencias/motor.py).
"""

import logging
from collections import deque
from datetime import timedelta

from atalaya.application.emergencias.puertos import IFuenteLecturas
from atalaya.application.shared.puertos import IReloj
from atalaya.domain.emergencias.motor import (
    LECTURAS_PARA_BAJAR,
    Evaluacion,
    decidir_cambio,
    evaluar,
)
from atalaya.domain.emergencias.repositorios import IRepoEventos, IRepoNodos
from atalaya.domain.emergencias.riesgo import Nivel, NuevoEvento

logger = logging.getLogger(__name__)
LOTE_LECTURAS = 500
# Al arrancar solo se miran las lecturas recientes: las viejas ya no describen el terreno.
VENTANA_INICIAL = timedelta(minutes=2)


class DetectarCambiosDeRiesgo:
    def __init__(
        self,
        fuente: IFuenteLecturas,
        nodos: IRepoNodos,
        eventos: IRepoEventos,
        reloj: IReloj,
    ) -> None:
        self._fuente = fuente
        self._nodos = nodos
        self._eventos = eventos
        self._reloj = reloj
        self._cursor: int | None = None
        self._ventanas: dict[str, deque[Evaluacion]] = {}
        self._conocidos: set[str] = set()

    @property
    def cursor(self) -> int | None:
        return self._cursor

    def _nivel_actual(self, nodo_id: str) -> Nivel:
        # Se lee cada vez: un evento de prueba del staff tambien cambia el nivel.
        ultimo = self._eventos.ultimo(nodo_id)
        return ultimo.nivel if ultimo else Nivel.NORMAL

    def ejecutar(self) -> list[int]:
        """Devuelve los ids de los eventos registrados."""
        desde = self._reloj.ahora() - VENTANA_INICIAL
        registrados = []
        for lectura in self._fuente.nuevas(self._cursor, desde, LOTE_LECTURAS):
            nodo_id = lectura.nodo_id
            if nodo_id not in self._conocidos:
                if self._nodos.asegurar(nodo_id):
                    logger.info("Nodo nuevo %s registrado sin zona.", nodo_id)
                self._conocidos.add(nodo_id)
            ventana = self._ventanas.setdefault(nodo_id, deque(maxlen=LECTURAS_PARA_BAJAR))
            ventana.append(evaluar(lectura))
            actual = self._nivel_actual(nodo_id)
            cambio = decidir_cambio(actual, list(ventana))
            if cambio is not None:
                nodo = self._nodos.obtener(nodo_id)
                evento_id = self._eventos.registrar(
                    NuevoEvento(
                        nodo_id,
                        (nodo.zona if nodo else "") or None,
                        cambio.nivel,
                        actual,
                        cambio.tipo,
                        cambio.motivo,
                        cambio.fuente,
                    )
                )
                registrados.append(evento_id)
                logger.info("Nodo %s: nivel %s a %s.", nodo_id, int(actual), int(cambio.nivel))
            self._cursor = lectura.id
        return registrados
