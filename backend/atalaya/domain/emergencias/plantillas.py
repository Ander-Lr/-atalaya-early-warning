"""Textos fijos por plantilla. Un LLM nunca decide si se envia: aqui no hay LLM."""

from dataclasses import dataclass

from atalaya.domain.emergencias.politica import Plantilla
from atalaya.domain.emergencias.riesgo import EventoRiesgo, TipoEvento

TIPOS = {
    TipoEvento.DESLIZAMIENTO: "DESLIZAMIENTO",
    TipoEvento.INUNDACION: "INUNDACIÓN",
    TipoEvento.NODO_OFFLINE: "SENSOR SIN SEÑAL",
}

TEXTOS = {
    Plantilla.PRECAUCION: (
        "⚠️ *PRECAUCIÓN – {zona}*. El sensor {nodo} detecta {motivo}. Mantente atento "
        "y ten lista tu mochila de emergencia. Ante cualquier novedad: ECU 911."
    ),
    Plantilla.PELIGRO: (
        "🔴 *ALERTA DE {tipo} – {zona}*. {motivo_frase}. *Evacúa ahora hacia {punto_seguro}* "
        "por {ruta}. No cruces quebradas ni ríos. Emergencias: 911."
    ),
    Plantilla.NODO_OFFLINE: (
        "ℹ️ El sensor {nodo} de {zona} perdió la señal. El equipo técnico fue notificado."
    ),
    Plantilla.FIN_ALERTA: (
        "✅ *{zona}*: las lecturas volvieron a la normalidad. Sigue las indicaciones oficiales."
    ),
}


@dataclass(frozen=True, slots=True)
class DatosZona:
    zona: str
    nombre_nodo: str | None = None
    punto_seguro: str | None = None
    ruta: str | None = None


def redactar(plantilla: Plantilla, evento: EventoRiesgo, datos: DatosZona) -> str:
    motivo = (evento.motivo or "").strip() or "un cambio en el terreno"
    return TEXTOS[plantilla].format(
        zona=datos.zona,
        nodo=datos.nombre_nodo or evento.nodo_id,
        motivo=motivo,
        motivo_frase=motivo[:1].upper() + motivo[1:],
        tipo=TIPOS[evento.tipo],
        punto_seguro=datos.punto_seguro or "el punto seguro más cercano",
        ruta=datos.ruta or "la ruta de evacuación señalizada",
    )
