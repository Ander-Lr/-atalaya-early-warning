"""Repositorios del modulo de emergencias sobre las tablas de Supabase.

Tablas y vistas: infra/supabase/emergencias.sql. Los telefonos se guardan
en E.164 con '+' (contrato del archivo 05) y el nucleo los usa sin '+'.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from atalaya.application.emergencias.puertos import PuntoLectura, ResumenAlerta
from atalaya.application.shared.puertos import IReloj
from atalaya.domain.emergencias.nodos import EstadoNodo
from atalaya.domain.emergencias.politica import Plantilla, Rol
from atalaya.domain.emergencias.repositorios import (
    AlertaPorReintentar,
    Destino,
    EstadoAlerta,
)
from atalaya.domain.emergencias.riesgo import EventoRiesgo, Nivel, NuevoEvento, TipoEvento
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.identificadores import IdPublico, id_publico
from atalaya.infrastructure.adapters.supabase.cliente import ClienteSupabase

# Un estado solo avanza: estos son los estados desde los que se puede llegar a cada uno.
DESDE = {
    EstadoAlerta.EN_COLA: ("fallido",),
    EstadoAlerta.ENVIADO: ("en_cola", "fallido"),
    EstadoAlerta.ENTREGADO: ("en_cola", "enviado"),
    EstadoAlerta.FALLIDO: ("en_cola",),
}


def _fecha(valor: Any) -> datetime | None:
    if not valor:
        return None
    return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))


def _numero(valor: Any) -> float | None:
    return None if valor is None else float(valor)


def _con_mas(telefono: str) -> str:
    return f"+{telefono.lstrip('+')}"


def _en_lista(valores: Sequence[str]) -> str:
    return f"in.({','.join(valores)})"


def evento(fila: dict[str, Any]) -> EventoRiesgo:
    anterior = fila.get("nivel_anterior")
    creado = _fecha(fila.get("created_at"))
    if creado is None:
        raise ValueError("Evento sin created_at.")
    return EventoRiesgo(
        id=int(fila["id"]),
        creado=creado,
        nodo_id=str(fila["nodo_id"]),
        zona=fila.get("zona") or None,
        nivel=Nivel.desde(fila["nivel"]),
        nivel_anterior=None if anterior is None else Nivel.desde(anterior),
        tipo=TipoEvento.desde(fila["tipo"]),
        motivo=fila.get("motivo"),
        fuente=str(fila.get("fuente") or "reglas"),
        probabilidad=_numero(fila.get("probabilidad")),
    )


def nodo(fila: dict[str, Any]) -> EstadoNodo:
    return EstadoNodo(
        nodo_id=str(fila["nodo_id"]),
        zona=str(fila.get("zona") or ""),
        nombre=fila.get("nombre"),
        tipo=fila.get("tipo"),
        lat=_numero(fila.get("lat")),
        lon=_numero(fila.get("lon")),
        punto_seguro=fila.get("punto_seguro"),
        ruta=fila.get("ruta"),
        ultima_lectura=_fecha(fila.get("ultima_lectura")),
        nivel=Nivel.desde(fila.get("nivel") or 0),
        ultimo_offline=_fecha(fila.get("ultimo_offline")),
    )


def suscriptor(fila: dict[str, Any]) -> Suscriptor:
    return Suscriptor(
        id=int(fila["id"]),
        telefono=str(fila["telefono"]).lstrip("+"),
        zona=str(fila["zona"]),
        rol=Rol(fila.get("rol") or "ciudadano"),
        nombre=fila.get("nombre"),
        activo=bool(fila.get("activo", True)),
    )


class RepoEventosSupabase:
    def __init__(self, cliente: ClienteSupabase) -> None:
        self._cliente = cliente

    def siguientes(
        self, despues_de: int | None, desde: datetime, limite: int
    ) -> Sequence[EventoRiesgo]:
        filtros = {"select": "*", "order": "id.asc", "limit": str(limite)}
        if despues_de is None:
            filtros["created_at"] = f"gte.{desde.isoformat()}"
        else:
            filtros["id"] = f"gt.{despues_de}"
        return [evento(f) for f in self._cliente.leer("eventos_riesgo", filtros)]

    def obtener(self, evento_id: int) -> EventoRiesgo | None:
        filas = self._cliente.leer("eventos_riesgo", {"select": "*", "id": f"eq.{evento_id}"})
        return evento(filas[0]) if filas else None

    def registrar(self, nuevo: NuevoEvento) -> int:
        filas = self._cliente.insertar(
            "eventos_riesgo",
            [
                {
                    "nodo_id": nuevo.nodo_id,
                    "zona": nuevo.zona,
                    "nivel": int(nuevo.nivel),
                    "nivel_anterior": None
                    if nuevo.nivel_anterior is None
                    else int(nuevo.nivel_anterior),
                    "tipo": nuevo.tipo.value,
                    "motivo": nuevo.motivo,
                    "fuente": nuevo.fuente.value,
                }
            ],
        )
        return int(filas[0]["id"])


class RepoNodosSupabase:
    def __init__(self, cliente: ClienteSupabase) -> None:
        self._cliente = cliente

    def estados(self) -> Sequence[EstadoNodo]:
        filas = self._cliente.leer("v_estado_nodos", {"select": "*", "order": "nodo_id.asc"})
        return [nodo(f) for f in filas]

    def obtener(self, nodo_id: str) -> EstadoNodo | None:
        filas = self._cliente.leer("v_estado_nodos", {"select": "*", "nodo_id": f"eq.{nodo_id}"})
        return nodo(filas[0]) if filas else None


class RepoSuscriptoresSupabase:
    def __init__(self, cliente: ClienteSupabase) -> None:
        self._cliente = cliente

    def activos(self, zona: str, rol: Rol) -> Sequence[Suscriptor]:
        filas = self._cliente.leer(
            "suscriptores",
            {
                "select": "*",
                "zona": f"eq.{zona}",
                "rol": f"eq.{rol.value}",
                "activo": "is.true",
                "order": "id.asc",
            },
        )
        return [suscriptor(f) for f in filas]

    def listar(self, limite: int) -> Sequence[Suscriptor]:
        filas = self._cliente.leer(
            "suscriptores",
            {
                "select": "*",
                "order": "id.desc",
                "limit": str(limite),
            },
        )
        return [suscriptor(f) for f in filas]

    def por_telefono(self, telefono: str) -> Suscriptor | None:
        filas = self._cliente.leer(
            "suscriptores",
            {
                "select": "*",
                "telefono": f"eq.{_con_mas(telefono)}",
            },
        )
        return suscriptor(filas[0]) if filas else None

    def guardar(self, nuevo: Suscriptor) -> Suscriptor:
        filas = self._cliente.insertar(
            "suscriptores",
            [
                {
                    "telefono": _con_mas(nuevo.telefono),
                    "zona": nuevo.zona,
                    "rol": nuevo.rol.value,
                    "nombre": nuevo.nombre,
                    "activo": True,
                }
            ],
            {"on_conflict": "telefono"},
            "resolution=merge-duplicates",
        )
        return suscriptor(filas[0])

    def dar_de_baja(self, telefono: str) -> int:
        return self._cliente.actualizar(
            "suscriptores",
            {"telefono": f"eq.{_con_mas(telefono)}", "activo": "is.true"},
            {"activo": False},
        )

    def eliminar(self, suscriptor_id: int) -> bool:
        return self._cliente.borrar("suscriptores", {"id": f"eq.{suscriptor_id}"}) > 0


class RepoAlertasSupabase:
    def __init__(self, cliente: ClienteSupabase, reloj: IReloj) -> None:
        self._cliente = cliente
        self._reloj = reloj

    def ultima(self, zona: str, plantilla: Plantilla) -> datetime | None:
        filas = self._cliente.leer(
            "alertas_enviadas",
            {
                "select": "enviado_at",
                "zona": f"eq.{zona}",
                "plantilla": f"eq.{plantilla.value}",
                "order": "enviado_at.desc",
                "limit": "1",
            },
        )
        return _fecha(filas[0]["enviado_at"]) if filas else None

    def encolar(
        self, evento_id: int, zona: str, plantilla: Plantilla, destinos: Sequence[Destino]
    ) -> Sequence[Destino]:
        if not destinos:
            return []
        filas = self._cliente.insertar(
            "alertas_enviadas",
            [
                {
                    "evento_id": evento_id,
                    "suscriptor_id": d.suscriptor_id,
                    "plantilla": plantilla.value,
                    "zona": zona,
                    "estado": EstadoAlerta.EN_COLA.value,
                    "envio_id": str(d.envio_id),
                }
                for d in destinos
            ],
            {"on_conflict": "evento_id,suscriptor_id"},
            "resolution=ignore-duplicates",
        )
        # PostgREST devuelve solo las filas que inserto: las repetidas no vuelven.
        nuevos = {str(f["envio_id"]) for f in filas}
        return [d for d in destinos if str(d.envio_id) in nuevos]

    def marcar(
        self,
        envio_id: IdPublico,
        estado: EstadoAlerta,
        id_externo: str | None = None,
        error: str | None = None,
    ) -> int:
        cambios: dict[str, Any] = {
            "estado": estado.value,
            "actualizado_at": self._reloj.ahora().isoformat(),
        }
        if id_externo:
            cambios["id_externo"] = id_externo
        if estado is EstadoAlerta.FALLIDO:
            cambios["error"] = (error or "")[:500]
        return self._cliente.actualizar(
            "alertas_enviadas",
            {"envio_id": f"eq.{envio_id}", "estado": _en_lista(DESDE[estado])},
            cambios,
        )

    def marcar_por_externo(self, id_externo: str, estado: EstadoAlerta) -> int:
        return self._cliente.actualizar(
            "alertas_enviadas",
            {"id_externo": f"eq.{id_externo}", "estado": _en_lista(DESDE[estado])},
            {"estado": estado.value, "actualizado_at": self._reloj.ahora().isoformat()},
        )

    def fallidas(self, evento_id: int) -> Sequence[AlertaPorReintentar]:
        filas = self._cliente.leer(
            "alertas_enviadas",
            {
                "select": "envio_id,plantilla,suscriptores(telefono)",
                "evento_id": f"eq.{evento_id}",
                "estado": "eq.fallido",
            },
        )
        resultado = []
        for fila in filas:
            datos = fila.get("suscriptores") or {}
            if not datos.get("telefono") or not fila.get("envio_id"):
                continue
            resultado.append(
                AlertaPorReintentar(
                    id_publico(str(fila["envio_id"]), "envio_id"),
                    str(datos["telefono"]).lstrip("+"),
                    Plantilla(fila["plantilla"]),
                )
            )
        return resultado


class ConsultasMonitoreoSupabase:
    def __init__(self, cliente: ClienteSupabase) -> None:
        self._cliente = cliente

    def lecturas(
        self, nodo_id: str, desde: datetime, cubeta_segundos: int
    ) -> Sequence[PuntoLectura]:
        filas = self._cliente.funcion(
            "lecturas_serie",
            {
                "p_nodo": nodo_id,
                "p_desde": desde.isoformat(),
                "p_cubeta": cubeta_segundos,
            },
        )
        puntos = []
        for f in filas:
            instante = _fecha(f.get("instante"))
            if instante is None:
                continue
            puntos.append(
                PuntoLectura(
                    instante=instante,
                    rot_x=_numero(f.get("rot_x")),
                    rot_y=_numero(f.get("rot_y")),
                    delta_incl=_numero(f.get("delta_incl")),
                    suelo=_numero(f.get("suelo")),
                    gota=_numero(f.get("gota")),
                    temperatura=_numero(f.get("temperatura")),
                    humedad_aire=_numero(f.get("humedad_aire")),
                    muestras=int(f.get("muestras") or 1),
                )
            )
        return puntos

    def eventos(self, limite: int) -> Sequence[EventoRiesgo]:
        filas = self._cliente.leer(
            "eventos_riesgo",
            {
                "select": "*",
                "order": "id.desc",
                "limit": str(limite),
            },
        )
        return [evento(f) for f in filas]

    def resumen_alertas(self, limite: int) -> Sequence[ResumenAlerta]:
        filas = self._cliente.leer(
            "v_resumen_alertas",
            {
                "select": "*",
                "order": "evento_id.desc",
                "limit": str(limite),
            },
        )
        return [
            ResumenAlerta(
                evento_id=int(f["evento_id"]),
                zona=f.get("zona"),
                plantilla=str(f.get("plantilla") or ""),
                total=int(f.get("total") or 0),
                en_cola=int(f.get("en_cola") or 0),
                enviados=int(f.get("enviados") or 0),
                entregados=int(f.get("entregados") or 0),
                fallidos=int(f.get("fallidos") or 0),
                ultima=_fecha(f.get("ultima")),
            )
            for f in filas
            if f.get("evento_id") is not None
        ]
