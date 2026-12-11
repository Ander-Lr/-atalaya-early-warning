"""Alta y baja de suscriptores: por WhatsApp (ALTA <zona>, BAJA) o desde el panel staff."""

from collections.abc import Sequence
from dataclasses import dataclass

from atalaya.application.emergencias.puertos import ICanalAlertas
from atalaya.application.shared.puertos import IGeneradorIds
from atalaya.domain.emergencias.politica import Rol
from atalaya.domain.emergencias.repositorios import IRepoNodos, IRepoSuscriptores
from atalaya.domain.emergencias.suscripcion import (
    ComandoBaja,
    Suscriptor,
    buscar_zona,
    interpretar,
    normalizar_telefono,
)
from atalaya.domain.shared.errores import DatosInvalidos, RecursoNoEncontrado, ServicioNoDisponible

MAX_LISTADO = 500


@dataclass(frozen=True, slots=True)
class RespuestaComando:
    accion: str  # alta, baja o zona_desconocida
    zona: str | None
    respuesta: str


def _zonas(nodos: IRepoNodos) -> list[str]:
    return sorted({n.zona for n in nodos.registrados() if n.zona})


class AtenderComando:
    """Lo llama el webhook de mensajes entrantes. Un texto sin comando no hace nada."""

    def __init__(
        self,
        suscriptores: IRepoSuscriptores,
        nodos: IRepoNodos,
        canal: ICanalAlertas,
        ids: IGeneradorIds,
    ) -> None:
        self._suscriptores = suscriptores
        self._nodos = nodos
        self._canal = canal
        self._ids = ids

    def ejecutar(self, telefono: str, texto: str) -> RespuestaComando | None:
        comando = interpretar(texto)
        if comando is None:
            return None
        numero = normalizar_telefono(telefono)
        if isinstance(comando, ComandoBaja):
            if not self._suscriptores.dar_de_baja(numero):
                return None
            return self._responder(
                numero,
                RespuestaComando(
                    "baja",
                    None,
                    "Listo: ya no recibirás alertas de emergencia. Escribe ALTA y tu "
                    "zona si quieres volver.",
                ),
            )
        zonas = _zonas(self._nodos)
        zona = buscar_zona(comando.zona_escrita, zonas)
        if zona is None:
            ejemplo = zonas[0] if zonas else "tu zona"
            disponibles = ", ".join(zonas) or "ninguna aún"
            return self._responder(
                numero,
                RespuestaComando(
                    "zona_desconocida",
                    None,
                    f"No reconozco esa zona. Zonas disponibles: {disponibles}. "
                    f"Escribe, por ejemplo: ALTA {ejemplo}",
                ),
            )
        anterior = self._suscriptores.por_telefono(numero)
        # Un numero de autoridad que se inscribe por WhatsApp no pierde su rol.
        rol = anterior.rol if anterior else Rol.CIUDADANO
        nombre = anterior.nombre if anterior else None
        self._suscriptores.guardar(Suscriptor(None, numero, zona, rol, nombre))
        return self._responder(
            numero,
            RespuestaComando(
                "alta",
                zona,
                f"✅ Quedaste suscrito a las alertas de {zona}. Te avisaremos por aquí si el "
                "sistema detecta riesgo. Escribe BAJA para salir.",
            ),
        )

    def _responder(self, numero: str, respuesta: RespuestaComando) -> RespuestaComando:
        # La suscripcion ya quedo guardada: si la confirmacion no sale, no se deshace.
        try:
            self._canal.enviar(self._ids.nuevo(), numero, respuesta.respuesta)
        except ServicioNoDisponible:
            pass
        return respuesta


@dataclass(frozen=True, slots=True)
class DatosSuscriptor:
    telefono: str
    zona: str
    rol: str = Rol.CIUDADANO.value
    nombre: str | None = None


class GestionarSuscriptores:
    """Panel staff: las autoridades se registran aqui; los vecinos, por WhatsApp."""

    def __init__(self, suscriptores: IRepoSuscriptores, nodos: IRepoNodos) -> None:
        self._suscriptores = suscriptores
        self._nodos = nodos

    def listar(self, limite: int = MAX_LISTADO) -> Sequence[Suscriptor]:
        return self._suscriptores.listar(max(1, min(limite, MAX_LISTADO)))

    def crear(self, datos: DatosSuscriptor) -> Suscriptor:
        zona = buscar_zona(datos.zona, _zonas(self._nodos))
        if zona is None:
            raise DatosInvalidos("La zona no corresponde a ningún nodo registrado.", "zona")
        try:
            rol = Rol(datos.rol)
        except ValueError as error:
            raise DatosInvalidos("El rol debe ser ciudadano o autoridad.", "rol") from error
        nombre = (datos.nombre or "").strip() or None
        return self._suscriptores.guardar(
            Suscriptor(None, normalizar_telefono(datos.telefono), zona, rol, nombre)
        )

    def eliminar(self, suscriptor_id: int) -> None:
        if not self._suscriptores.eliminar(suscriptor_id):
            raise RecursoNoEncontrado("El suscriptor no existe.")
