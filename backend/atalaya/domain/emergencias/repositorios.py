"""Repositorios del modulo de emergencias.

Los implementa la base propia de Atalaya. Las lecturas de los sensores no estan
aqui: llegan por IFuenteLecturas (application/emergencias/puertos.py) desde Supabase.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo
from atalaya.domain.emergencias.politica import Plantilla, Rol
from atalaya.domain.emergencias.riesgo import EventoRiesgo, NuevoEvento
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.identificadores import IdPublico


class EstadoAlerta(StrEnum):
    EN_COLA = "en_cola"
    ENVIADO = "enviado"
    ENTREGADO = "entregado"
    FALLIDO = "fallido"


@dataclass(frozen=True, slots=True)
class Destino:
    suscriptor_id: int
    telefono: str
    envio_id: IdPublico


@dataclass(frozen=True, slots=True)
class AlertaPorReintentar:
    envio_id: IdPublico
    telefono: str
    plantilla: Plantilla


class IRepoEventos(Protocol):
    def siguientes(
        self, despues_de: int | None, desde: datetime, limite: int
    ) -> Sequence[EventoRiesgo]:
        """Eventos en orden de id. Sin cursor, los creados desde 'desde'."""
        ...

    def obtener(self, evento_id: int) -> EventoRiesgo | None: ...

    def registrar(self, evento: NuevoEvento) -> int:
        """Inserta y devuelve el id."""
        ...

    def ultimo(self, nodo_id: str) -> EventoRiesgo | None:
        """El evento de riesgo mas reciente del nodo, sin contar los nodo_offline."""
        ...


class IRepoNodos(Protocol):
    def estados(self) -> Sequence[EstadoNodo]:
        """Nodos registrados con su ultima lectura. Necesita la fuente de lecturas."""
        ...

    def registrados(self) -> Sequence[EstadoNodo]:
        """Nodos registrados con su nivel, sin consultar las lecturas."""
        ...

    def obtener(self, nodo_id: str) -> EstadoNodo | None:
        """Datos del nodo y su nivel, sin la ultima lectura."""
        ...

    def asegurar(self, nodo_id: str) -> bool:
        """Registra sin zona un nodo que aparece en las lecturas. True si era nuevo."""
        ...

    def actualizar(self, nodo_id: str, datos: DatosNodo) -> EstadoNodo | None:
        """None si el nodo no esta registrado."""
        ...


class IRepoSuscriptores(Protocol):
    def activos(self, zona: str, rol: Rol) -> Sequence[Suscriptor]: ...

    def activos_de_todas_las_zonas(self, rol: Rol) -> Sequence[Suscriptor]:
        """Respaldo: cuando la zona del evento no tiene a quien avisar."""
        ...

    def listar(self, limite: int) -> Sequence[Suscriptor]: ...

    def por_telefono(self, telefono: str) -> Suscriptor | None: ...

    def guardar(self, suscriptor: Suscriptor) -> Suscriptor:
        """Alta o reactivacion por telefono: un numero es un solo suscriptor."""
        ...

    def dar_de_baja(self, telefono: str) -> int: ...

    def eliminar(self, suscriptor_id: int) -> bool: ...


class IRepoAlertas(Protocol):
    def ultima(self, zona: str, plantilla: Plantilla) -> datetime | None:
        """Cuando se aviso por ultima vez esa plantilla en la zona."""
        ...

    def encolar(
        self, evento_id: int, zona: str, plantilla: Plantilla, destinos: Sequence[Destino]
    ) -> Sequence[Destino]:
        """Registra en_cola y devuelve solo los nuevos: un suscriptor recibe un evento
        una sola vez aunque el trabajador lo procese dos veces."""
        ...

    def marcar(
        self,
        envio_id: IdPublico,
        estado: EstadoAlerta,
        id_externo: str | None = None,
        error: str | None = None,
    ) -> int: ...

    def marcar_por_externo(self, id_externo: str, estado: EstadoAlerta) -> int:
        """Solo avanza: un acuse tardio no devuelve 'entregado' a 'enviado'."""
        ...

    def fallidas(self, evento_id: int) -> Sequence[AlertaPorReintentar]: ...
