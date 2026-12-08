"""Reglas de dominio de las alertas de emergencia."""

from datetime import UTC, datetime, timedelta

import pytest

from atalaya.domain.emergencias.nodos import EstadoNodo, Rango
from atalaya.domain.emergencias.plantillas import DatosZona, redactar
from atalaya.domain.emergencias.politica import (
    SOLO_AUTORIDADES,
    TODOS,
    Plantilla,
    PoliticaAlertas,
)
from atalaya.domain.emergencias.riesgo import EventoRiesgo, Nivel, TipoEvento
from atalaya.domain.emergencias.suscripcion import (
    ComandoAlta,
    ComandoBaja,
    buscar_zona,
    interpretar,
    normalizar_telefono,
)
from atalaya.domain.shared.errores import DatosInvalidos

AHORA = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
POLITICA = PoliticaAlertas(espera_minutos=15, antiguedad_maxima_minutos=30)


def evento(
    nivel: int,
    anterior: int | None,
    tipo: TipoEvento = TipoEvento.DESLIZAMIENTO,
    hace: timedelta = timedelta(seconds=5),
) -> EventoRiesgo:
    return EventoRiesgo(
        1,
        AHORA - hace,
        "nodo1",
        "Valle Hermoso",
        Nivel(nivel),
        None if anterior is None else Nivel(anterior),
        tipo,
        "suelo saturado",
    )


@pytest.mark.parametrize(
    ("nivel", "anterior", "plantilla"),
    [
        (1, 0, Plantilla.PRECAUCION),
        (2, 1, Plantilla.PELIGRO),
        (2, 0, Plantilla.PELIGRO),
        (1, 2, Plantilla.PRECAUCION),
        (0, 2, Plantilla.FIN_ALERTA),
        (0, 1, Plantilla.FIN_ALERTA),
    ],
)
def test_cada_cambio_de_nivel_tiene_su_plantilla(
    nivel: int, anterior: int, plantilla: Plantilla
) -> None:
    decision = POLITICA.decidir(evento(nivel, anterior), None, AHORA)
    assert decision.enviar
    assert decision.plantilla is plantilla
    assert decision.audiencias == TODOS


def test_sin_cambio_de_nivel_no_se_avisa() -> None:
    assert not POLITICA.decidir(evento(2, 2), None, AHORA).enviar
    assert not POLITICA.decidir(evento(0, None), None, AHORA).enviar


def test_la_espera_evita_repetir_pero_la_escalada_a_peligro_siempre_sale() -> None:
    hace_poco = AHORA - timedelta(minutes=5)
    assert not POLITICA.decidir(evento(1, 0), hace_poco, AHORA).enviar
    assert POLITICA.decidir(evento(1, 0), AHORA - timedelta(minutes=16), AHORA).enviar
    assert POLITICA.decidir(evento(2, 1), hace_poco, AHORA).enviar
    # Bajar de peligro a precaucion no es escalada: respeta la espera.
    assert not POLITICA.decidir(evento(1, 2), hace_poco, AHORA).enviar


def test_un_evento_viejo_no_se_avisa() -> None:
    assert not POLITICA.decidir(evento(2, 1, hace=timedelta(minutes=31)), None, AHORA).enviar


def test_nodo_offline_va_solo_a_autoridades_aunque_el_nivel_no_cambie() -> None:
    decision = POLITICA.decidir(evento(1, 1, TipoEvento.NODO_OFFLINE), None, AHORA)
    assert decision.enviar
    assert decision.plantilla is Plantilla.NODO_OFFLINE
    assert decision.audiencias == SOLO_AUTORIDADES


def test_la_plantilla_de_peligro_incluye_punto_seguro_y_ruta() -> None:
    texto = redactar(
        Plantilla.PELIGRO,
        evento(2, 1),
        DatosZona("Valle Hermoso", "Talud 1", "la escuela", "la vía principal"),
    )
    assert "DESLIZAMIENTO" in texto and "Valle Hermoso" in texto
    assert "la escuela" in texto and "la vía principal" in texto
    assert "Suelo saturado" in texto


def test_sin_datos_del_nodo_la_plantilla_usa_textos_genericos() -> None:
    texto = redactar(Plantilla.PELIGRO, evento(2, 1), DatosZona("Valle Hermoso"))
    assert "el punto seguro más cercano" in texto


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("ALTA Valle Hermoso", ComandoAlta("VALLE HERMOSO")),
        ("  alta   valle hermosó ", ComandoAlta("VALLE HERMOSO")),
        ("Baja", ComandoBaja()),
        ("BAJA!", ComandoBaja()),
        ("no me den de baja", None),
        ("hola", None),
        ("", None),
    ],
)
def test_interpretar_comandos(texto: str, esperado: object) -> None:
    assert interpretar(texto) == esperado


def test_buscar_zona_tolera_tildes_y_partes_unicas() -> None:
    zonas = ["Valle Hermoso", "San Gabriel"]
    assert buscar_zona("valle hermoso", zonas) == "Valle Hermoso"
    assert buscar_zona("GABRIEL", zonas) == "San Gabriel"
    assert buscar_zona("Quito", zonas) is None
    assert buscar_zona("", zonas) is None


@pytest.mark.parametrize(
    ("crudo", "numero"),
    [
        ("0991234567", "593991234567"),
        ("+593 99 123 4567", "593991234567"),
        ("14155552671", "14155552671"),
    ],
)
def test_normalizar_telefono(crudo: str, numero: str) -> None:
    assert normalizar_telefono(crudo) == numero


@pytest.mark.parametrize("crudo", ["022345678", "123", "593221234567"])
def test_telefonos_invalidos(crudo: str) -> None:
    with pytest.raises(DatosInvalidos):
        normalizar_telefono(crudo)


def test_un_nodo_mudo_se_avisa_una_sola_vez_por_silencio() -> None:
    umbral = timedelta(seconds=60)
    ultima = AHORA - timedelta(seconds=90)
    nodo = EstadoNodo("nodo1", "Valle Hermoso", ultima_lectura=ultima)
    assert not nodo.en_linea(AHORA, umbral)
    assert nodo.requiere_aviso_offline(AHORA, umbral)
    avisado = EstadoNodo("nodo1", "Valle Hermoso", ultima_lectura=ultima, ultimo_offline=AHORA)
    assert not avisado.requiere_aviso_offline(AHORA, umbral)
    nunca_instalado = EstadoNodo("nodo2", "Valle Hermoso")
    assert not nunca_instalado.requiere_aviso_offline(AHORA, umbral)


def test_los_rangos_agrupan_en_unos_300_puntos() -> None:
    assert Rango.desde(None) is Rango.UNA_HORA
    assert Rango.QUINCE_MINUTOS.cubeta_segundos == 3
    assert Rango.UN_DIA.cubeta_segundos == 288
    with pytest.raises(DatosInvalidos):
        Rango.desde("2y")
