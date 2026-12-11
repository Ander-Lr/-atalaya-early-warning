"""Lo que muestra el dashboard y lo que hace el node-monitor."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from atalaya.application.emergencias.puertos import (
    IConsultasMonitoreo,
    PuntoLectura,
    ResumenAlerta,
)
from atalaya.application.shared.puertos import IReloj
from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo, Rango
from atalaya.domain.emergencias.repositorios import IRepoEventos, IRepoNodos
from atalaya.domain.emergencias.riesgo import (
    EventoRiesgo,
    Fuente,
    Nivel,
    NuevoEvento,
    TipoEvento,
)
from atalaya.domain.shared.errores import DatosInvalidos, RecursoNoEncontrado

MAX_EVENTOS = 100
MAX_NODO_ID = 64


@dataclass(frozen=True, slots=True)
class VistaNodo:
    estado: EstadoNodo
    en_linea: bool


class ConsultarNodos:
    def __init__(self, nodos: IRepoNodos, reloj: IReloj, umbral: timedelta) -> None:
        self._nodos = nodos
        self._reloj = reloj
        self._umbral = umbral

    def ejecutar(self) -> Sequence[VistaNodo]:
        ahora = self._reloj.ahora()
        return [VistaNodo(n, n.en_linea(ahora, self._umbral)) for n in self._nodos.estados()]


@dataclass(frozen=True, slots=True)
class SerieLecturas:
    nodo_id: str
    rango: Rango
    cubeta_segundos: int
    puntos: Sequence[PuntoLectura]


def _nodo_id(valor: str) -> str:
    limpio = valor.strip()
    if not limpio or len(limpio) > MAX_NODO_ID:
        raise DatosInvalidos("El nodo no es válido.", "nodo_id")
    return limpio


class ConsultarLecturas:
    def __init__(self, consultas: IConsultasMonitoreo, reloj: IReloj) -> None:
        self._consultas = consultas
        self._reloj = reloj

    def ejecutar(self, nodo_id: str, rango: Rango) -> SerieLecturas:
        nodo = _nodo_id(nodo_id)
        desde = self._reloj.ahora() - rango.duracion
        puntos = self._consultas.lecturas(nodo, desde, rango.cubeta_segundos)
        return SerieLecturas(nodo, rango, rango.cubeta_segundos, puntos)


class ListarEventos:
    def __init__(self, consultas: IConsultasMonitoreo) -> None:
        self._consultas = consultas

    def ejecutar(self, limite: int = 30) -> Sequence[EventoRiesgo]:
        return self._consultas.eventos(max(1, min(limite, MAX_EVENTOS)))


class ResumirAlertas:
    def __init__(self, consultas: IConsultasMonitoreo) -> None:
        self._consultas = consultas

    def ejecutar(self, limite: int = 20) -> Sequence[ResumenAlerta]:
        return self._consultas.resumen_alertas(max(1, min(limite, MAX_EVENTOS)))


class GestionarNodos:
    """El staff ve los nodos registrados y completa su zona, punto seguro y ruta."""

    def __init__(self, nodos: IRepoNodos) -> None:
        self._nodos = nodos

    def listar(self) -> Sequence[EstadoNodo]:
        return self._nodos.registrados()

    def actualizar(self, nodo_id: str, datos: DatosNodo) -> EstadoNodo:
        limpio = DatosNodo(
            datos.zona.strip(),
            (datos.nombre or "").strip() or None,
            (datos.punto_seguro or "").strip() or None,
            (datos.ruta or "").strip() or None,
            datos.lat,
            datos.lon,
        )
        nodo = self._nodos.actualizar(_nodo_id(nodo_id), limpio)
        if nodo is None:
            raise RecursoNoEncontrado("El nodo no está registrado.")
        return nodo


class ListarZonas:
    def __init__(self, nodos: IRepoNodos) -> None:
        self._nodos = nodos

    def ejecutar(self) -> list[str]:
        return sorted({n.zona for n in self._nodos.registrados() if n.zona})


@dataclass(frozen=True, slots=True)
class DatosEventoPrueba:
    nodo_id: str
    nivel: int
    tipo: str = TipoEvento.DESLIZAMIENTO.value
    motivo: str = "evento de prueba"


class CrearEventoPrueba:
    """Plan B del pitch: simular el evento sin hardware. Queda con fuente 'prueba'."""

    def __init__(self, eventos: IRepoEventos, nodos: IRepoNodos) -> None:
        self._eventos = eventos
        self._nodos = nodos

    def ejecutar(self, datos: DatosEventoPrueba) -> int:
        nodo = self._nodos.obtener(_nodo_id(datos.nodo_id))
        if nodo is None:
            raise RecursoNoEncontrado("El nodo no está registrado.")
        nivel = Nivel.desde(datos.nivel)
        return self._eventos.registrar(
            NuevoEvento(
                nodo.nodo_id,
                nodo.zona,
                nivel,
                nodo.nivel,
                TipoEvento.desde(datos.tipo),
                (datos.motivo or "evento de prueba").strip(),
                Fuente.PRUEBA,
            )
        )


class DetectarNodosSinSenal:
    """node-monitor: registra un evento nodo_offline por cada nodo que se callo.
    Ese evento lo atiende el trabajador de alertas como cualquier otro."""

    def __init__(
        self, nodos: IRepoNodos, eventos: IRepoEventos, reloj: IReloj, umbral: timedelta
    ) -> None:
        self._nodos = nodos
        self._eventos = eventos
        self._reloj = reloj
        self._umbral = umbral

    def ejecutar(self) -> list[str]:
        ahora = self._reloj.ahora()
        avisados = []
        for nodo in self._nodos.estados():
            ultima = nodo.ultima_lectura
            if ultima is None or not nodo.requiere_aviso_offline(ahora, self._umbral):
                continue
            segundos = int((ahora - ultima).total_seconds())
            self._eventos.registrar(
                NuevoEvento(
                    nodo.nodo_id,
                    nodo.zona,
                    nodo.nivel,
                    nodo.nivel,
                    TipoEvento.NODO_OFFLINE,
                    f"sin lecturas desde hace {segundos} s",
                    Fuente.MONITOR,
                )
            )
            avisados.append(nodo.nodo_id)
        return avisados
