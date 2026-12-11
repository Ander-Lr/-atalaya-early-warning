"""Repositorios de emergencias contra PostgreSQL y lecturas de Supabase simuladas."""

from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import MagicMock

import pytest

from atalaya.application.emergencias.alertas import AtenderEvento
from atalaya.application.emergencias.motor import DetectarCambiosDeRiesgo
from atalaya.domain.emergencias.motor import Lectura
from atalaya.domain.emergencias.politica import Plantilla, PoliticaAlertas, Rol
from atalaya.domain.emergencias.repositorios import Destino, EstadoAlerta
from atalaya.domain.emergencias.riesgo import Fuente, Nivel, NuevoEvento, TipoEvento
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.errores import ServicioNoDisponible
from atalaya.infrastructure.adapters.supabase.lecturas import (
    FuenteLecturasSupabase,
    a_lectura,
    agrupar,
)
from atalaya.infrastructure.persistence.emergencias.models import NodoMonitoreado
from atalaya.infrastructure.persistence.emergencias.repositorios import (
    ConsultasMonitoreoDjango,
    RepoAlertasDjango,
    RepoEventosDjango,
    RepoNodosDjango,
    RepoSuscriptoresDjango,
)
from tests.fakes.emergencias import CanalAlertasMemoria, FuenteLecturasMemoria
from tests.fakes.ids import GeneradorIdsSecuencial
from tests.fakes.reloj import RelojFijo

pytestmark = pytest.mark.django_db
AHORA = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
ZONA = "Valle Hermoso"


@pytest.fixture
def reloj() -> RelojFijo:
    return RelojFijo(AHORA)


@pytest.fixture
def nodo() -> NodoMonitoreado:
    return NodoMonitoreado.objects.create(
        nodo_id="Node1", zona=ZONA, punto_seguro="la escuela", ruta="la vía", creado=AHORA
    )


def nuevo(nivel: Nivel, tipo: TipoEvento = TipoEvento.DESLIZAMIENTO) -> NuevoEvento:
    return NuevoEvento("Node1", ZONA, nivel, None, tipo, "prueba", Fuente.PRUEBA)


# ─── Repositorios ─────────────────────────────────────────────────────────


def test_nodos_con_nivel_ultima_lectura_y_aviso_de_silencio(
    reloj: RelojFijo, nodo: NodoMonitoreado
) -> None:
    eventos = RepoEventosDjango(reloj)
    eventos.registrar(nuevo(Nivel.PELIGRO))
    eventos.registrar(nuevo(Nivel.PELIGRO, TipoEvento.NODO_OFFLINE))
    fuente = FuenteLecturasMemoria([Lectura(1, AHORA - timedelta(seconds=5), "Node1")])
    repo = RepoNodosDjango(fuente, reloj)
    [estado] = repo.estados()
    assert estado.nivel is Nivel.PELIGRO
    assert estado.ultima_lectura == AHORA - timedelta(seconds=5)
    assert estado.ultimo_offline == AHORA
    assert repo.obtener("Node1") is not None and repo.obtener("Node1").ultima_lectura is None  # type: ignore[union-attr]
    assert eventos.ultimo("Node1").tipo is TipoEvento.DESLIZAMIENTO  # type: ignore[union-attr]


def test_sin_supabase_el_estado_en_vivo_avisa_pero_el_registro_funciona(
    reloj: RelojFijo, nodo: NodoMonitoreado
) -> None:
    repo = RepoNodosDjango(None, reloj)
    with pytest.raises(ServicioNoDisponible, match="Supabase"):
        repo.estados()
    assert [n.zona for n in repo.registrados()] == [ZONA]
    assert repo.asegurar("Node7") is True
    assert repo.asegurar("Node7") is False


def test_un_numero_es_un_solo_suscriptor_y_la_baja_lo_desactiva(reloj: RelojFijo) -> None:
    repo = RepoSuscriptoresDjango(reloj)
    primero = repo.guardar(Suscriptor(None, "593991112222", ZONA))
    otra_vez = repo.guardar(Suscriptor(None, "593991112222", "San Gabriel", Rol.AUTORIDAD))
    assert primero.id == otra_vez.id and otra_vez.zona == "San Gabriel"
    assert repo.dar_de_baja("593991112222") == 1
    assert repo.activos("San Gabriel", Rol.AUTORIDAD) == []
    assert repo.guardar(Suscriptor(None, "593991112222", ZONA)).activo is True


def test_el_respaldo_lee_los_activos_de_todas_las_zonas(reloj: RelojFijo) -> None:
    repo = RepoSuscriptoresDjango(reloj)
    repo.guardar(Suscriptor(None, "593991110001", ZONA))
    repo.guardar(Suscriptor(None, "593991110002", "San Gabriel"))
    repo.guardar(Suscriptor(None, "593991110003", "San Gabriel", Rol.AUTORIDAD))
    repo.guardar(Suscriptor(None, "593991110004", ZONA))
    repo.dar_de_baja("593991110004")
    ciudadanos = repo.activos_de_todas_las_zonas(Rol.CIUDADANO)
    assert [s.telefono for s in ciudadanos] == ["593991110001", "593991110002"]
    assert len(repo.activos_de_todas_las_zonas(Rol.AUTORIDAD)) == 1


def test_las_alertas_no_se_repiten_y_su_estado_solo_avanza(
    reloj: RelojFijo, nodo: NodoMonitoreado
) -> None:
    evento_id = RepoEventosDjango(reloj).registrar(nuevo(Nivel.PELIGRO))
    vecino = RepoSuscriptoresDjango(reloj).guardar(Suscriptor(None, "593991112222", ZONA))
    assert vecino.id is not None
    ids = GeneradorIdsSecuencial()
    repo = RepoAlertasDjango(reloj)
    primero = Destino(vecino.id, vecino.telefono, ids.nuevo())
    assert repo.encolar(evento_id, ZONA, Plantilla.PELIGRO, [primero]) == [primero]
    repetido = Destino(vecino.id, vecino.telefono, ids.nuevo())
    assert repo.encolar(evento_id, ZONA, Plantilla.PELIGRO, [repetido]) == []
    assert repo.marcar(primero.envio_id, EstadoAlerta.ENVIADO, id_externo="wa.1") == 1
    assert repo.marcar_por_externo("wa.1", EstadoAlerta.ENTREGADO) == 1
    assert repo.marcar(primero.envio_id, EstadoAlerta.ENVIADO) == 0
    assert repo.ultima(ZONA, Plantilla.PELIGRO) == AHORA
    [resumen] = ConsultasMonitoreoDjango(FuenteLecturasMemoria()).resumen_alertas(10)
    assert (resumen.total, resumen.entregados) == (1, 1)


# ─── Recorrido completo: lecturas → motor → evento → WhatsApp ─────────────


def test_dos_lecturas_de_peligro_terminan_en_una_alerta(
    reloj: RelojFijo, nodo: NodoMonitoreado
) -> None:
    lecturas = [
        Lectura(1, AHORA - timedelta(seconds=6), "Node1", nivel_ia=2, confianza_ia=88),
        Lectura(2, AHORA - timedelta(seconds=3), "Node1", nivel_ia=2, confianza_ia=91),
    ]
    eventos, nodos = (
        RepoEventosDjango(reloj),
        RepoNodosDjango(FuenteLecturasMemoria(lecturas), reloj),
    )
    suscriptores = RepoSuscriptoresDjango(reloj)
    suscriptores.guardar(Suscriptor(None, "593991112222", ZONA))
    suscriptores.guardar(Suscriptor(None, "593990000001", ZONA, Rol.AUTORIDAD))
    motor = DetectarCambiosDeRiesgo(FuenteLecturasMemoria(lecturas), nodos, eventos, reloj)
    [evento_id] = motor.ejecutar()
    canal = CanalAlertasMemoria()
    atender = AtenderEvento(
        nodos,
        suscriptores,
        RepoAlertasDjango(reloj),
        canal,
        GeneradorIdsSecuencial(),
        reloj,
        PoliticaAlertas(15, 30),
    )
    resultado = atender.ejecutar(eventos.obtener(evento_id))  # type: ignore[arg-type]
    assert resultado.enviado and resultado.plantilla is Plantilla.PELIGRO
    assert canal.telefonos() == ["593990000001", "593991112222"]


# ─── Adaptador de Supabase ────────────────────────────────────────────────


def fila(n: int, segundos: int, **datos: Any) -> dict[str, Any]:
    instante = (AHORA + timedelta(seconds=segundos)).isoformat()
    return {"id": n, "created_at": instante, "nodo_id": "Node1", **datos}


def test_las_filas_del_programa_de_ia_se_leen_como_lecturas() -> None:
    lectura = a_lectura(
        fila(
            7,
            0,
            rot_x=1.5,
            suelo_20cm=40,
            alerta_deslizamiento=0,
            alerta_inundacion=1,
            nivel_riesgo_ia=1,
            confianza_ia=76.6,
            diagnostico_ia="PRECAUCIÓN PREVENTIVA",
        )
    )
    assert lectura is not None
    assert (lectura.nivel_ia, lectura.alerta_inundacion, lectura.suelo) == (1, True, 40.0)
    assert a_lectura({"id": 1}) is None


def test_la_serie_promedia_por_cubeta_y_respeta_los_huecos() -> None:
    puntos = agrupar(
        [fila(3, 70, rot_x=4), fila(1, 1, rot_x=2, suelo_20cm=None), fila(2, 2, rot_x=4)], 60
    )
    assert [(p.rot_x, p.muestras) for p in puntos] == [(3.0, 2), (4.0, 1)]
    assert puntos[0].suelo is None


def test_la_fuente_pide_solo_lecturas_nuevas_y_pagina_la_serie() -> None:
    cliente = MagicMock()
    cliente.leer.side_effect = [
        [fila(5, 0, nivel_riesgo_ia=0)],
        [fila(i, i) for i in range(1000)],
        [],
    ]
    fuente = FuenteLecturasSupabase(cliente)
    assert [lectura.id for lectura in fuente.nuevas(4, AHORA, 50)] == [5]
    assert cliente.leer.call_args_list[0].args[1]["id"] == "gt.4"
    fuente.serie("Node1", AHORA, 60)
    paginas = [c.args[1].get("offset") for c in cliente.leer.call_args_list[1:]]
    assert paginas == ["0", "1000"]
