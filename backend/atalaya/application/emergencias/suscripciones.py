"""Alta y baja de suscriptores: por WhatsApp (ALTA <zona>, BAJA) o desde el panel staff."""

import csv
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
    normalizar,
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


# ── Importacion por CSV ───────────────────────────────────────────
MAX_FILAS_CSV = 5000
MAX_ERRORES = 100
COLUMNAS = ("telefono", "zona", "nombre", "rol")
# Encabezados que se aceptan para cada columna, ya normalizados.
SINONIMOS = {
    "TELEFONO": "telefono",
    "CELULAR": "telefono",
    "NUMERO": "telefono",
    "WHATSAPP": "telefono",
    "PHONE": "telefono",
    "ZONA": "zona",
    "NOMBRE": "nombre",
    "NAME": "nombre",
    "ROL": "rol",
}


@dataclass(frozen=True, slots=True)
class ErrorFila:
    linea: int
    motivo: str


@dataclass(frozen=True, slots=True)
class ResultadoImportacion:
    nuevos: int
    actualizados: int
    errores: Sequence[ErrorFila]
    total_errores: int


def _separador(primera_linea: str) -> str:
    # Excel en espanol guarda con punto y coma.
    return ";" if primera_linea.count(";") > primera_linea.count(",") else ","


def _columnas(fila: list[str]) -> dict[str, int] | None:
    """Indices por columna si la fila es un encabezado; None si ya son datos."""
    indices: dict[str, int] = {}
    for i, celda in enumerate(fila):
        columna = SINONIMOS.get(normalizar(celda))
        if columna and columna not in indices:
            indices[columna] = i
    return indices if "telefono" in indices else None


class ImportarSuscriptores:
    """Panel staff: alta masiva desde un CSV con telefono, zona, nombre y rol.

    El encabezado es opcional; sin el, las columnas van en ese orden. Una fila
    sin zona usa la zona elegida en el panel. Una fila con error no detiene el
    resto: se informa con su numero de linea.
    """

    def __init__(self, suscriptores: IRepoSuscriptores, nodos: IRepoNodos) -> None:
        self._suscriptores = suscriptores
        self._nodos = nodos

    def ejecutar(self, texto: str, zona_por_defecto: str | None = None) -> ResultadoImportacion:
        lineas = texto.splitlines()
        if not any(linea.strip() for linea in lineas):
            raise DatosInvalidos("El archivo está vacío.", "archivo")
        filas = list(csv.reader(lineas, delimiter=_separador(lineas[0])))
        indices = _columnas(filas[0])
        inicio = 1 if indices else 0
        indices = indices or {c: i for i, c in enumerate(COLUMNAS)}
        if len(filas) - inicio > MAX_FILAS_CSV:
            raise DatosInvalidos(f"El archivo supera las {MAX_FILAS_CSV} filas.", "archivo")
        zonas = _zonas(self._nodos)
        if not zonas:
            raise DatosInvalidos("Primero asigna una zona a algún nodo.", "zona")
        defecto = (zona_por_defecto or "").strip()
        nuevos = actualizados = 0
        errores: list[ErrorFila] = []
        vistos: set[str] = set()
        for linea, fila in enumerate(filas[inicio:], start=inicio + 1):
            if not any(c.strip() for c in fila):
                continue

            def celda(columna: str, fila: list[str] = fila) -> str:
                i = indices.get(columna)
                return fila[i].strip() if i is not None and i < len(fila) else ""

            try:
                suscriptor = self._suscriptor(
                    celda("telefono"),
                    celda("zona") or defecto,
                    celda("rol"),
                    celda("nombre"),
                    zonas,
                )
            except DatosInvalidos as error:
                errores.append(ErrorFila(linea, error.mensaje))
                continue
            if suscriptor.telefono in vistos:
                errores.append(ErrorFila(linea, "El teléfono está repetido en el archivo."))
                continue
            vistos.add(suscriptor.telefono)
            existia = self._suscriptores.por_telefono(suscriptor.telefono) is not None
            self._suscriptores.guardar(suscriptor)
            if existia:
                actualizados += 1
            else:
                nuevos += 1
        return ResultadoImportacion(nuevos, actualizados, errores[:MAX_ERRORES], len(errores))

    @staticmethod
    def _suscriptor(
        telefono: str, zona_escrita: str, rol_escrito: str, nombre: str, zonas: list[str]
    ) -> Suscriptor:
        if not telefono:
            raise DatosInvalidos("Falta el teléfono.", "telefono")
        if not zona_escrita:
            raise DatosInvalidos("Falta la zona y no elegiste una por defecto.", "zona")
        zona = buscar_zona(zona_escrita, zonas)
        if zona is None:
            raise DatosInvalidos(f"La zona «{zona_escrita[:40]}» no existe.", "zona")
        try:
            rol = Rol((rol_escrito or Rol.CIUDADANO.value).strip().lower())
        except ValueError as error:
            raise DatosInvalidos("El rol debe ser ciudadano o autoridad.", "rol") from error
        return Suscriptor(None, normalizar_telefono(telefono), zona, rol, nombre or None)
