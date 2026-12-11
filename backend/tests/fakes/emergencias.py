"""Fakes en memoria del modulo de emergencias."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime

from atalaya.application.emergencias.puertos import PuntoLectura, ResumenAlerta
from atalaya.domain.emergencias.motor import Lectura
from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo
from atalaya.domain.emergencias.politica import Plantilla, Rol
from atalaya.domain.emergencias.repositorios import (
    AlertaPorReintentar,
    Destino,
    EstadoAlerta,
)
from atalaya.domain.emergencias.riesgo import EventoRiesgo, NuevoEvento
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.errores import ServicioNoDisponible
from atalaya.domain.shared.identificadores import IdPublico
from tests.fakes.reloj import RelojFijo


class RepoEventosMemoria:
    def __init__(self, reloj: RelojFijo, eventos: Sequence[EventoRiesgo] = ()) -> None:
        self._reloj = reloj
        self.eventos = list(eventos)
        self.registrados: list[NuevoEvento] = []

    def siguientes(
        self, despues_de: int | None, desde: datetime, limite: int
    ) -> Sequence[EventoRiesgo]:
        if despues_de is None:
            elegidos = [e for e in self.eventos if e.creado >= desde]
        else:
            elegidos = [e for e in self.eventos if e.id > despues_de]
        return sorted(elegidos, key=lambda e: e.id)[:limite]

    def obtener(self, evento_id: int) -> EventoRiesgo | None:
        return next((e for e in self.eventos if e.id == evento_id), None)

    def registrar(self, evento: NuevoEvento) -> int:
        self.registrados.append(evento)
        nuevo_id = max((e.id for e in self.eventos), default=0) + 1
        self.eventos.append(
            EventoRiesgo(
                nuevo_id,
                self._reloj.ahora(),
                evento.nodo_id,
                evento.zona,
                evento.nivel,
                evento.nivel_anterior,
                evento.tipo,
                evento.motivo,
                evento.fuente.value,
            )
        )
        return nuevo_id

    def ultimo(self, nodo_id: str) -> EventoRiesgo | None:
        propios = [
            e for e in self.eventos if e.nodo_id == nodo_id and e.tipo.value != "nodo_offline"
        ]
        return max(propios, key=lambda e: e.id) if propios else None


class RepoNodosMemoria:
    def __init__(self, nodos: Sequence[EstadoNodo] = ()) -> None:
        self.nodos = list(nodos)

    def estados(self) -> Sequence[EstadoNodo]:
        return list(self.nodos)

    def registrados(self) -> Sequence[EstadoNodo]:
        return [replace(n, ultima_lectura=None) for n in self.nodos]

    def obtener(self, nodo_id: str) -> EstadoNodo | None:
        return next((n for n in self.nodos if n.nodo_id == nodo_id), None)

    def actualizar(self, nodo_id: str, datos: DatosNodo) -> EstadoNodo | None:
        actual = self.obtener(nodo_id)
        if actual is None:
            return None
        nuevo = replace(
            actual,
            zona=datos.zona,
            nombre=datos.nombre,
            punto_seguro=datos.punto_seguro,
            ruta=datos.ruta,
            lat=datos.lat,
            lon=datos.lon,
        )
        self.nodos[self.nodos.index(actual)] = nuevo
        return nuevo

    def asegurar(self, nodo_id: str) -> bool:
        if self.obtener(nodo_id) is not None:
            return False
        self.nodos.append(EstadoNodo(nodo_id, ""))
        return True


class RepoSuscriptoresMemoria:
    def __init__(self, suscriptores: Sequence[Suscriptor] = ()) -> None:
        self.suscriptores: list[Suscriptor] = []
        for s in suscriptores:
            self.guardar(s)

    def activos(self, zona: str, rol: Rol) -> Sequence[Suscriptor]:
        return [s for s in self.suscriptores if s.zona == zona and s.rol is rol and s.activo]

    def activos_de_todas_las_zonas(self, rol: Rol) -> Sequence[Suscriptor]:
        return [s for s in self.suscriptores if s.rol is rol and s.activo]

    def listar(self, limite: int) -> Sequence[Suscriptor]:
        return list(reversed(self.suscriptores))[:limite]

    def por_telefono(self, telefono: str) -> Suscriptor | None:
        return next((s for s in self.suscriptores if s.telefono == telefono), None)

    def guardar(self, suscriptor: Suscriptor) -> Suscriptor:
        anterior = self.por_telefono(suscriptor.telefono)
        if anterior is not None:
            self.suscriptores.remove(anterior)
            guardado = replace(suscriptor, id=anterior.id, activo=True)
        else:
            guardado = replace(suscriptor, id=len(self.suscriptores) + 100, activo=True)
        self.suscriptores.append(guardado)
        return guardado

    def dar_de_baja(self, telefono: str) -> int:
        cambiados = 0
        for i, s in enumerate(self.suscriptores):
            if s.telefono == telefono and s.activo:
                self.suscriptores[i] = replace(s, activo=False)
                cambiados += 1
        return cambiados

    def eliminar(self, suscriptor_id: int) -> bool:
        antes = len(self.suscriptores)
        self.suscriptores = [s for s in self.suscriptores if s.id != suscriptor_id]
        return len(self.suscriptores) < antes


class RepoAlertasMemoria:
    """Cada fila: evento, suscriptor, plantilla, zona, estado, envio_id, telefono, fecha."""

    def __init__(self, reloj: RelojFijo) -> None:
        self._reloj = reloj
        self.filas: list[dict[str, object]] = []

    def ultima(self, zona: str, plantilla: Plantilla) -> datetime | None:
        fechas: list[datetime] = []
        for f in self.filas:
            fecha = f["fecha"]
            if f["zona"] == zona and f["plantilla"] is plantilla and isinstance(fecha, datetime):
                fechas.append(fecha)
        return max(fechas) if fechas else None

    def encolar(
        self, evento_id: int, zona: str, plantilla: Plantilla, destinos: Sequence[Destino]
    ) -> Sequence[Destino]:
        nuevos = []
        for d in destinos:
            if any(
                f["evento"] == evento_id and f["suscriptor"] == d.suscriptor_id for f in self.filas
            ):
                continue
            self.filas.append(
                {
                    "evento": evento_id,
                    "suscriptor": d.suscriptor_id,
                    "plantilla": plantilla,
                    "zona": zona,
                    "estado": EstadoAlerta.EN_COLA,
                    "envio_id": d.envio_id,
                    "telefono": d.telefono,
                    "fecha": self._reloj.ahora(),
                    "externo": None,
                }
            )
            nuevos.append(d)
        return nuevos

    def marcar(
        self,
        envio_id: IdPublico,
        estado: EstadoAlerta,
        id_externo: str | None = None,
        error: str | None = None,
    ) -> int:
        cambiados = 0
        for f in self.filas:
            if f["envio_id"] == envio_id:
                f["estado"] = estado
                if id_externo:
                    f["externo"] = id_externo
                cambiados += 1
        return cambiados

    def marcar_por_externo(self, id_externo: str, estado: EstadoAlerta) -> int:
        cambiados = 0
        for f in self.filas:
            if f["externo"] == id_externo and f["estado"] is not EstadoAlerta.FALLIDO:
                f["estado"] = estado
                cambiados += 1
        return cambiados

    def fallidas(self, evento_id: int) -> Sequence[AlertaPorReintentar]:
        return [
            AlertaPorReintentar(f["envio_id"], str(f["telefono"]), f["plantilla"])  # type: ignore[arg-type]
            for f in self.filas
            if f["evento"] == evento_id and f["estado"] is EstadoAlerta.FALLIDO
        ]

    def estados(self) -> list[EstadoAlerta]:
        return [f["estado"] for f in self.filas]  # type: ignore[misc]


class CanalAlertasMemoria:
    def __init__(self, rechazar: Sequence[str] = (), caido: bool = False) -> None:
        self.enviados: list[tuple[IdPublico, str, str]] = []
        self._rechazar = set(rechazar)
        self.caido = caido

    def enviar(self, envio_id: IdPublico, telefono: str, texto: str) -> bool:
        if self.caido:
            raise ServicioNoDisponible("WhatsApp no está disponible.")
        if telefono in self._rechazar:
            return False
        self.enviados.append((envio_id, telefono, texto))
        return True

    def telefonos(self) -> list[str]:
        return [t for _, t, _ in self.enviados]


class FuenteLecturasMemoria:
    def __init__(self, lecturas: Sequence[Lectura] = ()) -> None:
        self.lecturas = list(lecturas)

    def nuevas(self, despues_de: int | None, desde: datetime, limite: int) -> Sequence[Lectura]:
        if despues_de is None:
            elegidas = [lectura for lectura in self.lecturas if lectura.creado >= desde]
        else:
            elegidas = [lectura for lectura in self.lecturas if lectura.id > despues_de]
        return sorted(elegidas, key=lambda lectura: lectura.id)[:limite]

    def ultima(self, nodo_id: str) -> datetime | None:
        fechas = [lectura.creado for lectura in self.lecturas if lectura.nodo_id == nodo_id]
        return max(fechas) if fechas else None

    def serie(self, nodo_id: str, desde: datetime, cubeta_segundos: int) -> Sequence[PuntoLectura]:
        return [PuntoLectura(desde, rot_x=1.0)]


class ConsultasMonitoreoMemoria:
    def __init__(self) -> None:
        self.pedidas: list[tuple[str, datetime, int]] = []
        self.limites: list[int] = []

    def lecturas(
        self, nodo_id: str, desde: datetime, cubeta_segundos: int
    ) -> Sequence[PuntoLectura]:
        self.pedidas.append((nodo_id, desde, cubeta_segundos))
        return [PuntoLectura(desde, rot_x=1.0)]

    def eventos(self, limite: int) -> Sequence[EventoRiesgo]:
        self.limites.append(limite)
        return []

    def resumen_alertas(self, limite: int) -> Sequence[ResumenAlerta]:
        self.limites.append(limite)
        return []
