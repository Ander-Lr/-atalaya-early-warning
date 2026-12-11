"""Repositorios de emergencias sobre la base propia de Atalaya (Django ORM).

Los nodos combinan el registro propio con la ultima lectura de la fuente
(Supabase). Los telefonos se guardan solo con digitos, igual que en el nucleo.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from django.db.models import Count, Max, OuterRef, Q, QuerySet, Subquery

from atalaya.application.emergencias.puertos import (
    IFuenteLecturas,
    PuntoLectura,
    ResumenAlerta,
)
from atalaya.application.shared.puertos import IReloj
from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo
from atalaya.domain.emergencias.politica import Plantilla, Rol
from atalaya.domain.emergencias.repositorios import (
    AlertaPorReintentar,
    Destino,
    EstadoAlerta,
)
from atalaya.domain.emergencias.riesgo import EventoRiesgo, Nivel, NuevoEvento, TipoEvento
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.errores import ServicioNoDisponible
from atalaya.domain.shared.identificadores import IdPublico, id_publico
from atalaya.infrastructure.persistence.emergencias.models import (
    AlertaEnviadaModelo,
    EventoRiesgoModelo,
    NodoMonitoreado,
    SuscriptorModelo,
)

OFFLINE = TipoEvento.NODO_OFFLINE.value
SIN_LECTURAS = "Supabase no está configurado: crea backend/.env.supabase y vuelve a levantar."

# Un estado solo avanza: estos son los estados desde los que se puede llegar a cada uno.
DESDE = {
    EstadoAlerta.EN_COLA: ("fallido",),
    EstadoAlerta.ENVIADO: ("en_cola", "fallido"),
    EstadoAlerta.ENTREGADO: ("en_cola", "enviado"),
    EstadoAlerta.FALLIDO: ("en_cola",),
}


def a_evento(fila: EventoRiesgoModelo) -> EventoRiesgo:
    return EventoRiesgo(
        id=fila.id,
        creado=fila.creado,
        nodo_id=fila.nodo_id,
        zona=fila.zona or None,
        nivel=Nivel.desde(fila.nivel),
        nivel_anterior=None if fila.nivel_anterior is None else Nivel.desde(fila.nivel_anterior),
        tipo=TipoEvento.desde(fila.tipo),
        motivo=fila.motivo or None,
        fuente=fila.fuente,
        probabilidad=fila.probabilidad,
    )


def a_suscriptor(fila: SuscriptorModelo) -> Suscriptor:
    return Suscriptor(
        id=fila.id,
        telefono=fila.telefono,
        zona=fila.zona,
        rol=Rol(fila.rol),
        nombre=fila.nombre or None,
        activo=fila.activo,
    )


class RepoEventosDjango:
    def __init__(self, reloj: IReloj) -> None:
        self._reloj = reloj

    def siguientes(
        self, despues_de: int | None, desde: datetime, limite: int
    ) -> Sequence[EventoRiesgo]:
        filas = EventoRiesgoModelo.objects.order_by("id")
        if despues_de is None:
            filas = filas.filter(creado__gte=desde)
        else:
            filas = filas.filter(id__gt=despues_de)
        return [a_evento(f) for f in filas[:limite]]

    def obtener(self, evento_id: int) -> EventoRiesgo | None:
        fila = EventoRiesgoModelo.objects.filter(id=evento_id).first()
        return a_evento(fila) if fila else None

    def registrar(self, evento: NuevoEvento) -> int:
        fila = EventoRiesgoModelo.objects.create(
            creado=self._reloj.ahora(),
            nodo_id=evento.nodo_id,
            zona=evento.zona,
            nivel=int(evento.nivel),
            nivel_anterior=None if evento.nivel_anterior is None else int(evento.nivel_anterior),
            tipo=evento.tipo.value,
            motivo=evento.motivo,
            fuente=evento.fuente.value,
        )
        return fila.id

    def ultimo(self, nodo_id: str) -> EventoRiesgo | None:
        fila = (
            EventoRiesgoModelo.objects.filter(nodo_id=nodo_id)
            .exclude(tipo=OFFLINE)
            .order_by("-id")
            .first()
        )
        return a_evento(fila) if fila else None


class RepoNodosDjango:
    """Sin fuente (Supabase sin configurar) el estado en vivo no esta disponible,
    pero el registro y el nivel de cada nodo si."""

    def __init__(self, fuente: IFuenteLecturas | None, reloj: IReloj) -> None:
        self._fuente = fuente
        self._reloj = reloj

    def _con_nivel(self) -> QuerySet[NodoMonitoreado]:
        # Nivel y ultimo aviso de silencio en la misma consulta: sin N+1.
        eventos = EventoRiesgoModelo.objects.filter(nodo_id=OuterRef("pk"))
        return NodoMonitoreado.objects.annotate(
            nivel_actual=Subquery(
                eventos.exclude(tipo=OFFLINE).order_by("-id").values("nivel")[:1]
            ),
            ultimo_offline=Subquery(
                eventos.filter(tipo=OFFLINE).order_by("-id").values("creado")[:1]
            ),
        ).order_by("nodo_id")

    @staticmethod
    def _a_estado(fila: Any, ultima_lectura: datetime | None = None) -> EstadoNodo:
        return EstadoNodo(
            nodo_id=fila.nodo_id,
            zona=fila.zona,
            nombre=fila.nombre or None,
            tipo=fila.tipo or None,
            lat=fila.lat,
            lon=fila.lon,
            punto_seguro=fila.punto_seguro or None,
            ruta=fila.ruta or None,
            ultima_lectura=ultima_lectura,
            nivel=Nivel.desde(fila.nivel_actual or 0),
            ultimo_offline=fila.ultimo_offline,
        )

    def registrados(self) -> Sequence[EstadoNodo]:
        return [self._a_estado(f) for f in self._con_nivel()]

    def estados(self) -> Sequence[EstadoNodo]:
        fuente = self._fuente
        if fuente is None:
            raise ServicioNoDisponible(SIN_LECTURAS)
        return [self._a_estado(f, fuente.ultima(f.nodo_id)) for f in self._con_nivel()]

    def obtener(self, nodo_id: str) -> EstadoNodo | None:
        fila = self._con_nivel().filter(nodo_id=nodo_id).first()
        return self._a_estado(fila) if fila else None

    def actualizar(self, nodo_id: str, datos: DatosNodo) -> EstadoNodo | None:
        cambiados = NodoMonitoreado.objects.filter(nodo_id=nodo_id).update(
            zona=datos.zona,
            nombre=datos.nombre or "",
            punto_seguro=datos.punto_seguro or "",
            ruta=datos.ruta or "",
            lat=datos.lat,
            lon=datos.lon,
        )
        return self.obtener(nodo_id) if cambiados else None

    def asegurar(self, nodo_id: str) -> bool:
        _, creado = NodoMonitoreado.objects.get_or_create(
            nodo_id=nodo_id, defaults={"creado": self._reloj.ahora()}
        )
        return creado


class RepoSuscriptoresDjango:
    def __init__(self, reloj: IReloj) -> None:
        self._reloj = reloj

    def activos(self, zona: str, rol: Rol) -> Sequence[Suscriptor]:
        filas = SuscriptorModelo.objects.filter(zona=zona, rol=rol.value, activo=True)
        return [a_suscriptor(f) for f in filas.order_by("id")]

    def activos_de_todas_las_zonas(self, rol: Rol) -> Sequence[Suscriptor]:
        filas = SuscriptorModelo.objects.filter(rol=rol.value, activo=True).order_by("id")
        return [a_suscriptor(f) for f in filas.iterator(chunk_size=500)]

    def listar(self, limite: int) -> Sequence[Suscriptor]:
        return [a_suscriptor(f) for f in SuscriptorModelo.objects.order_by("-id")[:limite]]

    def por_telefono(self, telefono: str) -> Suscriptor | None:
        fila = SuscriptorModelo.objects.filter(telefono=telefono).first()
        return a_suscriptor(fila) if fila else None

    def guardar(self, suscriptor: Suscriptor) -> Suscriptor:
        """Alta o reactivacion por telefono: un numero es un solo suscriptor."""
        datos = {
            "zona": suscriptor.zona,
            "rol": suscriptor.rol.value,
            "nombre": suscriptor.nombre or "",
            "activo": True,
        }
        fila = SuscriptorModelo.objects.filter(telefono=suscriptor.telefono).first()
        if fila is None:
            fila = SuscriptorModelo.objects.create(
                telefono=suscriptor.telefono, creado=self._reloj.ahora(), **datos
            )
        else:
            for campo, valor in datos.items():
                setattr(fila, campo, valor)
            fila.save(update_fields=list(datos))
        return a_suscriptor(fila)

    def dar_de_baja(self, telefono: str) -> int:
        return SuscriptorModelo.objects.filter(telefono=telefono, activo=True).update(activo=False)

    def eliminar(self, suscriptor_id: int) -> bool:
        borrados, _ = SuscriptorModelo.objects.filter(id=suscriptor_id).delete()
        return borrados > 0


class RepoAlertasDjango:
    def __init__(self, reloj: IReloj) -> None:
        self._reloj = reloj

    def ultima(self, zona: str, plantilla: Plantilla) -> datetime | None:
        fila = (
            AlertaEnviadaModelo.objects.filter(zona=zona, plantilla=plantilla.value)
            .order_by("-enviado_at")
            .values_list("enviado_at", flat=True)
            .first()
        )
        return fila

    def encolar(
        self, evento_id: int, zona: str, plantilla: Plantilla, destinos: Sequence[Destino]
    ) -> Sequence[Destino]:
        if not destinos:
            return []
        ahora = self._reloj.ahora()
        AlertaEnviadaModelo.objects.bulk_create(
            [
                AlertaEnviadaModelo(
                    evento_id=evento_id,
                    suscriptor_id=d.suscriptor_id,
                    plantilla=plantilla.value,
                    zona=zona,
                    estado=EstadoAlerta.EN_COLA.value,
                    envio_id=d.envio_id,
                    enviado_at=ahora,
                    actualizado_at=ahora,
                )
                for d in destinos
            ],
            ignore_conflicts=True,
        )
        # Las repetidas (mismo evento y suscriptor) no se insertan: su envio_id no existe.
        insertados = set(
            AlertaEnviadaModelo.objects.filter(
                envio_id__in=[d.envio_id for d in destinos]
            ).values_list("envio_id", flat=True)
        )
        return [d for d in destinos if d.envio_id in insertados]

    def marcar(
        self,
        envio_id: IdPublico,
        estado: EstadoAlerta,
        id_externo: str | None = None,
        error: str | None = None,
    ) -> int:
        cambios: dict[str, Any] = {"estado": estado.value, "actualizado_at": self._reloj.ahora()}
        if id_externo:
            cambios["id_externo"] = id_externo[:100]
        if estado is EstadoAlerta.FALLIDO:
            cambios["error"] = (error or "")[:500]
        return AlertaEnviadaModelo.objects.filter(
            envio_id=envio_id, estado__in=DESDE[estado]
        ).update(**cambios)

    def marcar_por_externo(self, id_externo: str, estado: EstadoAlerta) -> int:
        return AlertaEnviadaModelo.objects.filter(
            id_externo=id_externo, estado__in=DESDE[estado]
        ).update(estado=estado.value, actualizado_at=self._reloj.ahora())

    def fallidas(self, evento_id: int) -> Sequence[AlertaPorReintentar]:
        filas = AlertaEnviadaModelo.objects.filter(
            evento_id=evento_id, estado=EstadoAlerta.FALLIDO.value
        ).select_related("suscriptor")
        return [
            AlertaPorReintentar(
                id_publico(str(f.envio_id), "envio_id"),
                f.suscriptor.telefono,
                Plantilla(f.plantilla),
            )
            for f in filas
        ]


class ConsultasMonitoreoDjango:
    """Series desde la fuente de lecturas; eventos y alertas desde la base propia."""

    def __init__(self, fuente: IFuenteLecturas) -> None:
        self._fuente = fuente

    def lecturas(
        self, nodo_id: str, desde: datetime, cubeta_segundos: int
    ) -> Sequence[PuntoLectura]:
        return self._fuente.serie(nodo_id, desde, cubeta_segundos)

    def eventos(self, limite: int) -> Sequence[EventoRiesgo]:
        return [a_evento(f) for f in EventoRiesgoModelo.objects.order_by("-id")[:limite]]

    def resumen_alertas(self, limite: int) -> Sequence[ResumenAlerta]:
        filas = (
            AlertaEnviadaModelo.objects.values("evento_id")
            .annotate(
                zona_max=Max("zona"),
                plantilla_max=Max("plantilla"),
                total=Count("id"),
                en_cola=Count("id", filter=Q(estado="en_cola")),
                enviados=Count("id", filter=Q(estado="enviado")),
                entregados=Count("id", filter=Q(estado="entregado")),
                fallidos=Count("id", filter=Q(estado="fallido")),
                ultima=Max("actualizado_at"),
            )
            .order_by("-evento_id")[:limite]
        )
        return [
            ResumenAlerta(
                evento_id=f["evento_id"],
                zona=f["zona_max"],
                plantilla=f["plantilla_max"] or "",
                total=f["total"],
                en_cola=f["en_cola"],
                enviados=f["enviados"],
                entregados=f["entregados"],
                fallidos=f["fallidos"],
                ultima=f["ultima"],
            )
            for f in filas
        ]
