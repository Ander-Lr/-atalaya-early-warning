"""Motor de riesgo: reglas, IA del nodo y confirmacion de los cambios de nivel."""

from datetime import UTC, datetime, timedelta

import pytest

from atalaya.application.emergencias.monitoreo import GestionarNodos
from atalaya.application.emergencias.motor import DetectarCambiosDeRiesgo
from atalaya.application.emergencias.puertos import IFuenteLecturas
from atalaya.domain.emergencias.motor import Evaluacion, Lectura, decidir_cambio, evaluar
from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo
from atalaya.domain.emergencias.riesgo import Fuente, Nivel, NuevoEvento, TipoEvento
from atalaya.domain.shared.errores import DatosInvalidos, RecursoNoEncontrado
from tests.fakes.emergencias import FuenteLecturasMemoria, RepoEventosMemoria, RepoNodosMemoria
from tests.fakes.reloj import RelojFijo

AHORA = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
ZONA = "Valle Hermoso"


def lectura(n: int, nodo: str = "Node1", **datos: object) -> Lectura:
    return Lectura(n, AHORA - timedelta(seconds=60 - n), nodo, **datos)  # type: ignore[arg-type]


def ev(nivel: int) -> Evaluacion:
    return Evaluacion(Nivel(nivel), TipoEvento.DESLIZAMIENTO, f"nivel {nivel}", Fuente.REGLAS)


# ─── Una lectura ──────────────────────────────────────────────────────────


def test_terreno_estable_es_normal() -> None:
    resultado = evaluar(lectura(1, rot_x=2, suelo=30, gota=0, nivel_ia=0, confianza_ia=79))
    assert resultado.nivel is Nivel.NORMAL


def test_las_alertas_del_programa_del_nodo_son_peligro() -> None:
    desl = evaluar(lectura(1, alerta_deslizamiento=True))
    inun = evaluar(lectura(2, alerta_inundacion=True, suelo=90, gota=70))
    assert (desl.nivel, desl.tipo) == (Nivel.PELIGRO, TipoEvento.DESLIZAMIENTO)
    assert (inun.nivel, inun.tipo) == (Nivel.PELIGRO, TipoEvento.INUNDACION)


def test_la_inclinacion_usa_el_eje_mas_inclinado() -> None:
    assert evaluar(lectura(1, rot_x=3, rot_y=-14)).nivel is Nivel.PRECAUCION
    assert evaluar(lectura(2, rot_x=-30)).nivel is Nivel.PELIGRO


def test_la_ia_sube_el_nivel_si_confia_lo_suficiente() -> None:
    confiada = evaluar(
        lectura(1, nivel_ia=2, confianza_ia=85, diagnostico_ia="PELIGRO CRÍTICO DE DESLIZAMIENTO")
    )
    dudosa = evaluar(lectura(2, nivel_ia=2, confianza_ia=40))
    assert confiada.nivel is Nivel.PELIGRO and confiada.fuente is Fuente.MODELO
    assert "PELIGRO CRÍTICO" in confiada.motivo
    assert dudosa.nivel is Nivel.NORMAL


def test_las_reglas_mandan_si_ven_mas_riesgo_que_la_ia() -> None:
    resultado = evaluar(lectura(1, rot_x=30, nivel_ia=1, confianza_ia=90))
    assert resultado.nivel is Nivel.PELIGRO and resultado.fuente is Fuente.REGLAS


# ─── Confirmacion de cambios ──────────────────────────────────────────────


def test_una_lectura_suelta_no_alarma() -> None:
    assert decidir_cambio(Nivel.NORMAL, [ev(0), ev(2)]) is None


def test_dos_lecturas_seguidas_suben_el_nivel_confirmado() -> None:
    cambio = decidir_cambio(Nivel.NORMAL, [ev(1), ev(2)])
    assert cambio is not None and cambio.nivel is Nivel.PRECAUCION
    cambio = decidir_cambio(Nivel.NORMAL, [ev(2), ev(2)])
    assert cambio is not None and cambio.nivel is Nivel.PELIGRO


def test_bajar_necesita_cinco_lecturas_tranquilas() -> None:
    assert decidir_cambio(Nivel.PELIGRO, [ev(0)] * 4) is None
    cambio = decidir_cambio(Nivel.PELIGRO, [ev(0)] * 5)
    assert cambio is not None and cambio.nivel is Nivel.NORMAL
    cambio = decidir_cambio(Nivel.PELIGRO, [ev(1), ev(0), ev(1), ev(0), ev(0)])
    assert cambio is not None and cambio.nivel is Nivel.PRECAUCION


def test_sin_cambios_no_hay_evento() -> None:
    assert decidir_cambio(Nivel.PELIGRO, [ev(2)] * 5) is None


# ─── Caso de uso ──────────────────────────────────────────────────────────


class Escenario:
    def __init__(self, lecturas: list[Lectura]) -> None:
        self.reloj = RelojFijo(AHORA)
        self.fuente = FuenteLecturasMemoria(lecturas)
        self.nodos = RepoNodosMemoria([EstadoNodo("Node1", ZONA)])
        self.eventos = RepoEventosMemoria(self.reloj)
        fuente: IFuenteLecturas = self.fuente
        self.motor = DetectarCambiosDeRiesgo(fuente, self.nodos, self.eventos, self.reloj)


def test_el_motor_registra_la_subida_y_la_vuelta_a_la_calma() -> None:
    tranquilas = [lectura(i, rot_x=1) for i in range(3, 8)]
    e = Escenario([lectura(1, rot_x=30), lectura(2, rot_x=31), *tranquilas])
    registrados = e.motor.ejecutar()
    niveles = [(r.nivel_anterior, r.nivel) for r in e.eventos.registrados]
    assert len(registrados) == 2
    assert niveles == [(Nivel.NORMAL, Nivel.PELIGRO), (Nivel.PELIGRO, Nivel.NORMAL)]
    assert all(r.zona == ZONA for r in e.eventos.registrados)
    assert e.motor.cursor == 7


def test_el_motor_avanza_su_cursor_y_no_repite() -> None:
    e = Escenario([lectura(1, rot_x=30), lectura(2, rot_x=30)])
    assert len(e.motor.ejecutar()) == 1
    assert e.motor.ejecutar() == []
    e.fuente.lecturas.append(lectura(3, rot_x=30))
    assert e.motor.ejecutar() == []


def test_un_nodo_nuevo_se_registra_sin_zona_y_su_evento_queda_sin_zona() -> None:
    e = Escenario([lectura(1, "Node9", rot_x=40), lectura(2, "Node9", rot_x=40)])
    e.motor.ejecutar()
    assert e.nodos.obtener("Node9") is not None
    assert e.eventos.registrados[0].zona is None


def test_el_nivel_actual_incluye_los_eventos_de_prueba() -> None:
    e = Escenario([lectura(i, rot_x=1) for i in range(1, 6)])
    e.eventos.registrar(
        NuevoEvento(
            "Node1", ZONA, Nivel.PELIGRO, None, TipoEvento.DESLIZAMIENTO, "x", Fuente.PRUEBA
        )
    )
    e.motor.ejecutar()
    assert e.eventos.registrados[-1].nivel is Nivel.NORMAL


# ─── Nodos ────────────────────────────────────────────────────────────────


def test_el_staff_completa_la_zona_de_un_nodo_nuevo() -> None:
    e = Escenario([])
    e.nodos.asegurar("Node9")
    gestion = GestionarNodos(e.nodos)
    nodo = gestion.actualizar("Node9", DatosNodo("  San Gabriel ", "Talud 9", " la escuela ", ""))
    assert (nodo.zona, nodo.punto_seguro, nodo.ruta) == ("San Gabriel", "la escuela", None)
    with pytest.raises(RecursoNoEncontrado):
        gestion.actualizar("NoExiste", DatosNodo("Zona"))
    with pytest.raises(DatosInvalidos):
        DatosNodo("   ")
    with pytest.raises(DatosInvalidos):
        DatosNodo("Zona", lat=120)
