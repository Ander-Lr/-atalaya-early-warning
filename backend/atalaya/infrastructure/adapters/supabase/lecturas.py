"""Lecturas de los sensores desde Supabase (tabla lecturas_sensores). Solo lectura.

Es la tabla que escribe el programa de IA del nodo: sensores, alertas por umbral
(alerta_deslizamiento, alerta_inundacion) y diagnostico del modelo
(nivel_riesgo_ia, confianza_ia, diagnostico_ia). Atalaya no crea nada en Supabase.
"""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from atalaya.application.emergencias.puertos import PuntoLectura
from atalaya.domain.emergencias.motor import Lectura
from atalaya.infrastructure.adapters.supabase.cliente import ClienteSupabase

TABLA = "lecturas_sensores"
COLUMNAS_MOTOR = (
    "id,created_at,nodo_id,rot_x,rot_y,suelo_20cm,gota_lluvia,alerta_deslizamiento,"
    "alerta_inundacion,nivel_riesgo_ia,confianza_ia,diagnostico_ia"
)
COLUMNAS_SERIE = "created_at,rot_x,rot_y,suelo_20cm,gota_lluvia,temperatura,humedad_aire"
# PostgREST entrega como maximo 1000 filas por pagina. Para la grafica alcanza con
# las mas recientes: en rangos largos se muestran las ultimas MAX_FILAS_SERIE lecturas.
PAGINA = 1000
MAX_FILAS_SERIE = 20_000
CAMPOS_SERIE = ("rot_x", "rot_y", "suelo", "gota", "temperatura", "humedad_aire")


def _fecha(valor: Any) -> datetime | None:
    if not valor:
        return None
    return datetime.fromisoformat(str(valor).replace("Z", "+00:00"))


def _numero(valor: Any) -> float | None:
    try:
        return None if valor is None else float(valor)
    except (TypeError, ValueError):
        return None


def _entero(valor: Any) -> int | None:
    numero = _numero(valor)
    return None if numero is None else int(numero)


def a_lectura(fila: dict[str, Any]) -> Lectura | None:
    creado = _fecha(fila.get("created_at"))
    if creado is None or fila.get("id") is None or not fila.get("nodo_id"):
        return None
    return Lectura(
        id=int(fila["id"]),
        creado=creado,
        nodo_id=str(fila["nodo_id"]),
        rot_x=_numero(fila.get("rot_x")),
        rot_y=_numero(fila.get("rot_y")),
        suelo=_numero(fila.get("suelo_20cm")),
        gota=_numero(fila.get("gota_lluvia")),
        alerta_deslizamiento=bool(_entero(fila.get("alerta_deslizamiento"))),
        alerta_inundacion=bool(_entero(fila.get("alerta_inundacion"))),
        nivel_ia=_entero(fila.get("nivel_riesgo_ia")),
        confianza_ia=_numero(fila.get("confianza_ia")),
        diagnostico_ia=fila.get("diagnostico_ia"),
    )


def agrupar(filas: Sequence[dict[str, Any]], cubeta_segundos: int) -> list[PuntoLectura]:
    """Promedio por cubeta de tiempo, en orden. Ignora los valores que faltan."""
    cubeta = max(cubeta_segundos, 1)
    grupos: dict[int, dict[str, list[float]]] = {}
    cuentas: dict[int, int] = {}
    for fila in filas:
        instante = _fecha(fila.get("created_at"))
        if instante is None:
            continue
        clave = int(instante.timestamp()) // cubeta * cubeta
        valores = {
            "rot_x": fila.get("rot_x"),
            "rot_y": fila.get("rot_y"),
            "suelo": fila.get("suelo_20cm"),
            "gota": fila.get("gota_lluvia"),
            "temperatura": fila.get("temperatura"),
            "humedad_aire": fila.get("humedad_aire"),
        }
        grupo = grupos.setdefault(clave, {campo: [] for campo in CAMPOS_SERIE})
        for campo, valor in valores.items():
            numero = _numero(valor)
            if numero is not None:
                grupo[campo].append(numero)
        cuentas[clave] = cuentas.get(clave, 0) + 1

    def promedio(datos: list[float]) -> float | None:
        return sum(datos) / len(datos) if datos else None

    return [
        PuntoLectura(
            instante=datetime.fromtimestamp(clave, UTC),
            rot_x=promedio(grupos[clave]["rot_x"]),
            rot_y=promedio(grupos[clave]["rot_y"]),
            suelo=promedio(grupos[clave]["suelo"]),
            gota=promedio(grupos[clave]["gota"]),
            temperatura=promedio(grupos[clave]["temperatura"]),
            humedad_aire=promedio(grupos[clave]["humedad_aire"]),
            muestras=cuentas[clave],
        )
        for clave in sorted(grupos)
    ]


class FuenteLecturasSupabase:
    def __init__(self, cliente: ClienteSupabase) -> None:
        self._cliente = cliente

    def nuevas(self, despues_de: int | None, desde: datetime, limite: int) -> Sequence[Lectura]:
        filtros = {"select": COLUMNAS_MOTOR, "order": "id.asc", "limit": str(limite)}
        if despues_de is None:
            filtros["created_at"] = f"gte.{desde.isoformat()}"
        else:
            filtros["id"] = f"gt.{despues_de}"
        lecturas = (a_lectura(f) for f in self._cliente.leer(TABLA, filtros))
        return [lectura for lectura in lecturas if lectura is not None]

    def ultima(self, nodo_id: str) -> datetime | None:
        filas = self._cliente.leer(
            TABLA,
            {
                "select": "created_at",
                "nodo_id": f"eq.{nodo_id}",
                "order": "created_at.desc",
                "limit": "1",
            },
        )
        return _fecha(filas[0].get("created_at")) if filas else None

    def serie(self, nodo_id: str, desde: datetime, cubeta_segundos: int) -> Sequence[PuntoLectura]:
        filas: list[dict[str, Any]] = []
        while len(filas) < MAX_FILAS_SERIE:
            pagina = self._cliente.leer(
                TABLA,
                {
                    "select": COLUMNAS_SERIE,
                    "nodo_id": f"eq.{nodo_id}",
                    "created_at": f"gte.{desde.isoformat()}",
                    "order": "created_at.desc",
                    "limit": str(PAGINA),
                    "offset": str(len(filas)),
                },
            )
            filas.extend(pagina)
            if len(pagina) < PAGINA:
                break
        return agrupar(filas, cubeta_segundos)
