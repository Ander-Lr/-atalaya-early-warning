"""Convertir cada evento de riesgo en mensajes de WhatsApp para la zona.

El trabajador tareas_emergencias llama a ProcesarEventosRiesgo cada pocos
segundos. Cada alerta se registra en_cola antes de salir: si el proceso se cae
a mitad de camino, al volver no se repite a quien ya se le aviso.

Respaldo: si el nodo no tiene zona o su zona no tiene a quien avisar, la alerta
sale a los suscriptores activos de todas las zonas. Una alerta nunca se pierde
en silencio; si no hay ningun numero registrado, el resultado lo dice.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from atalaya.application.emergencias.puertos import ICanalAlertas
from atalaya.application.shared.puertos import IGeneradorIds, IReloj
from atalaya.domain.emergencias.plantillas import DatosZona, redactar
from atalaya.domain.emergencias.politica import Plantilla, PoliticaAlertas, Rol
from atalaya.domain.emergencias.repositorios import (
    Destino,
    EstadoAlerta,
    IRepoAlertas,
    IRepoEventos,
    IRepoNodos,
    IRepoSuscriptores,
)
from atalaya.domain.emergencias.riesgo import EventoRiesgo
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.errores import RecursoNoEncontrado, ServicioNoDisponible
from atalaya.domain.shared.identificadores import IdPublico

logger = logging.getLogger(__name__)
LOTE_EVENTOS = 50
SIN_NUMEROS = "No hay ningún número registrado para avisar."
RESPALDO = "La zona no tiene números: se avisó a todas las zonas."


@dataclass(frozen=True, slots=True)
class ResultadoAlerta:
    evento_id: int
    enviado: bool
    motivo: str
    plantilla: Plantilla | None = None
    aceptados: int = 0
    fallidos: int = 0
    respaldo: bool = False


class _Despachador:
    """Lo comun a enviar y reintentar: un fallo del canal queda registrado, no se pierde."""

    def __init__(self, alertas: IRepoAlertas, canal: ICanalAlertas) -> None:
        self._alertas = alertas
        self._canal = canal

    def enviar(self, envio_id: IdPublico, telefono: str, texto: str) -> bool:
        try:
            aceptado = self._canal.enviar(envio_id, telefono, texto)
        except ServicioNoDisponible as error:
            self._alertas.marcar(envio_id, EstadoAlerta.FALLIDO, error=error.mensaje)
            return False
        if not aceptado:
            self._alertas.marcar(
                envio_id, EstadoAlerta.FALLIDO, error="WhatsApp rechazó el número."
            )
        return aceptado


def _datos_zona(nodos: IRepoNodos, evento: EventoRiesgo) -> tuple[str | None, DatosZona]:
    """La zona registrada (o None) y los datos del texto. Sin zona, el texto
    nombra al nodo: el mensaje igual dice donde esta el riesgo."""
    nodo = nodos.obtener(evento.nodo_id)
    zona = evento.zona or (nodo.zona if nodo else None) or None
    if nodo is None:
        return zona, DatosZona(zona or evento.nodo_id)
    etiqueta = zona or nodo.nombre or evento.nodo_id
    return zona, DatosZona(etiqueta, nodo.nombre, nodo.punto_seguro, nodo.ruta)


class AtenderEvento:
    def __init__(
        self,
        nodos: IRepoNodos,
        suscriptores: IRepoSuscriptores,
        alertas: IRepoAlertas,
        canal: ICanalAlertas,
        ids: IGeneradorIds,
        reloj: IReloj,
        politica: PoliticaAlertas,
    ) -> None:
        self._nodos = nodos
        self._suscriptores = suscriptores
        self._alertas = alertas
        self._despachador = _Despachador(alertas, canal)
        self._ids = ids
        self._reloj = reloj
        self._politica = politica

    def _audiencias(
        self, zona: str | None, roles: tuple[Rol, ...]
    ) -> tuple[list[tuple[Rol, Sequence[Suscriptor]]], bool]:
        """Los suscriptores por rol, en orden. Si la zona no tiene a nadie para esos
        roles, los de todas las zonas (respaldo = True)."""
        de_la_zona = [(rol, self._suscriptores.activos(zona, rol) if zona else []) for rol in roles]
        if any(lista for _, lista in de_la_zona):
            return de_la_zona, False
        return [(rol, self._suscriptores.activos_de_todas_las_zonas(rol)) for rol in roles], True

    def ejecutar(self, evento: EventoRiesgo) -> ResultadoAlerta:
        zona, datos = _datos_zona(self._nodos, evento)
        plantilla = self._politica.plantilla_para(evento)
        ultima = self._alertas.ultima(datos.zona, plantilla) if plantilla else None
        decision = self._politica.decidir(evento, ultima, self._reloj.ahora())
        if not decision.enviar or decision.plantilla is None:
            return ResultadoAlerta(evento.id, False, decision.motivo)
        audiencias, respaldo = self._audiencias(zona, decision.audiencias)
        if not any(lista for _, lista in audiencias):
            logger.warning("Evento %s: %s", evento.id, SIN_NUMEROS)
            return ResultadoAlerta(evento.id, False, SIN_NUMEROS, decision.plantilla)
        texto = redactar(decision.plantilla, evento, datos)
        aceptados = fallidos = 0
        # Mismo evento, dos envios: primero autoridades y despues ciudadanos.
        for _, lista in audiencias:
            destinos = [
                Destino(s.id, s.telefono, self._ids.nuevo()) for s in lista if s.id is not None
            ]
            if not destinos:
                continue
            nuevos = self._alertas.encolar(evento.id, datos.zona, decision.plantilla, destinos)
            for destino in nuevos:
                if self._despachador.enviar(destino.envio_id, destino.telefono, texto):
                    aceptados += 1
                else:
                    fallidos += 1
        logger.info(
            "Evento %s: plantilla %s, %s aceptados, %s fallidos%s.",
            evento.id,
            decision.plantilla.value,
            aceptados,
            fallidos,
            " (respaldo a todas las zonas)" if respaldo else "",
        )
        return ResultadoAlerta(
            evento.id,
            True,
            RESPALDO if respaldo else decision.motivo,
            decision.plantilla,
            aceptados,
            fallidos,
            respaldo,
        )


class ProcesarEventosRiesgo:
    """Lee los eventos nuevos con un cursor por id. Al arrancar revisa los recientes,
    asi un evento que llego con Atalaya apagado se avisa al volver."""

    def __init__(
        self,
        eventos: IRepoEventos,
        atender: AtenderEvento,
        reloj: IReloj,
        politica: PoliticaAlertas,
    ) -> None:
        self._eventos = eventos
        self._atender = atender
        self._reloj = reloj
        self._politica = politica
        self._cursor: int | None = None

    @property
    def cursor(self) -> int | None:
        return self._cursor

    def ejecutar(self) -> Sequence[ResultadoAlerta]:
        desde = self._reloj.ahora() - timedelta(minutes=self._politica.antiguedad_maxima_minutos)
        resultados = []
        for evento in self._eventos.siguientes(self._cursor, desde, LOTE_EVENTOS):
            # Si algo falla aqui, el cursor no avanza y el evento se reintenta.
            resultados.append(self._atender.ejecutar(evento))
            self._cursor = evento.id
        return resultados


class ReintentarAlertas:
    """Vuelve a enviar las alertas fallidas de un evento. Lo pide el staff."""

    def __init__(
        self,
        eventos: IRepoEventos,
        nodos: IRepoNodos,
        alertas: IRepoAlertas,
        canal: ICanalAlertas,
    ) -> None:
        self._eventos = eventos
        self._nodos = nodos
        self._alertas = alertas
        self._despachador = _Despachador(alertas, canal)

    def ejecutar(self, evento_id: int) -> int:
        evento = self._eventos.obtener(evento_id)
        if evento is None:
            raise RecursoNoEncontrado("El evento no existe.")
        _, datos = _datos_zona(self._nodos, evento)
        aceptados = 0
        for fallida in self._alertas.fallidas(evento_id):
            self._alertas.marcar(fallida.envio_id, EstadoAlerta.EN_COLA)
            texto = redactar(fallida.plantilla, evento, datos)
            aceptados += self._despachador.enviar(fallida.envio_id, fallida.telefono, texto)
        return aceptados


ACUSES = {
    "enviado": EstadoAlerta.ENVIADO,
    "entregado": EstadoAlerta.ENTREGADO,
    "leido": EstadoAlerta.ENTREGADO,
}


class RegistrarEstadoAlerta:
    """Lo que avisa el gateway. Si el envio no es una alerta, no cambia nada."""

    def __init__(self, alertas: IRepoAlertas) -> None:
        self._alertas = alertas

    def por_resultado(
        self, envio_id: IdPublico, enviado: bool, id_externo: str | None, error: str | None
    ) -> int:
        if enviado:
            return self._alertas.marcar(envio_id, EstadoAlerta.ENVIADO, id_externo=id_externo)
        return self._alertas.marcar(
            envio_id, EstadoAlerta.FALLIDO, error=error or "WhatsApp no entregó el mensaje."
        )

    def por_acuse(self, id_externo: str, estado: str) -> int:
        nuevo = ACUSES.get(estado)
        if nuevo is None or not id_externo.strip():
            return 0
        return self._alertas.marcar_por_externo(id_externo.strip(), nuevo)
