"""Casos de uso de emergencias con fakes: sin Supabase, WhatsApp ni red."""

from datetime import UTC, datetime, timedelta

import pytest

from atalaya.application.emergencias.alertas import (
    SIN_NUMEROS,
    AtenderEvento,
    ProcesarEventosRiesgo,
    RegistrarEstadoAlerta,
    ReintentarAlertas,
)
from atalaya.application.emergencias.monitoreo import (
    ConsultarLecturas,
    ConsultarNodos,
    CrearEventoPrueba,
    DatosEventoPrueba,
    DetectarNodosSinSenal,
    ListarEventos,
)
from atalaya.application.emergencias.puertos import IConsultasMonitoreo
from atalaya.application.emergencias.suscripciones import (
    AtenderComando,
    DatosSuscriptor,
    GestionarSuscriptores,
    ImportarSuscriptores,
)
from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo, Rango
from atalaya.domain.emergencias.politica import Plantilla, PoliticaAlertas, Rol
from atalaya.domain.emergencias.repositorios import (
    EstadoAlerta,
    IRepoAlertas,
    IRepoEventos,
    IRepoNodos,
    IRepoSuscriptores,
)
from atalaya.domain.emergencias.riesgo import EventoRiesgo, Fuente, Nivel, TipoEvento
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.domain.shared.errores import DatosInvalidos, RecursoNoEncontrado
from tests.fakes.emergencias import (
    CanalAlertasMemoria,
    ConsultasMonitoreoMemoria,
    RepoAlertasMemoria,
    RepoEventosMemoria,
    RepoNodosMemoria,
    RepoSuscriptoresMemoria,
)
from tests.fakes.ids import GeneradorIdsSecuencial
from tests.fakes.reloj import RelojFijo

AHORA = datetime(2026, 12, 11, 8, 0, tzinfo=UTC)
ZONA = "Valle Hermoso"
AUTORIDAD = "593990000001"
VECINO = "593990000002"
OTRA_ZONA = "593990000003"


class Escenario:
    def __init__(self, eventos: list[EventoRiesgo] | None = None) -> None:
        self.reloj = RelojFijo(AHORA)
        self.nodos = RepoNodosMemoria(
            [
                EstadoNodo(
                    "nodo1",
                    ZONA,
                    "Talud 1",
                    punto_seguro="la escuela",
                    ruta="la vía principal",
                    ultima_lectura=AHORA - timedelta(seconds=2),
                    nivel=Nivel.PRECAUCION,
                )
            ]
        )
        self.suscriptores = RepoSuscriptoresMemoria(
            [
                Suscriptor(None, VECINO, ZONA),
                Suscriptor(None, AUTORIDAD, ZONA, Rol.AUTORIDAD),
                Suscriptor(None, OTRA_ZONA, "San Gabriel"),
            ]
        )
        self.alertas = RepoAlertasMemoria(self.reloj)
        self.canal = CanalAlertasMemoria()
        self.eventos = RepoEventosMemoria(self.reloj, eventos or [])
        self.ids = GeneradorIdsSecuencial()
        self.politica = PoliticaAlertas()

    def atender(self) -> AtenderEvento:
        return AtenderEvento(
            self.nodos,
            self.suscriptores,
            self.alertas,
            self.canal,
            self.ids,
            self.reloj,
            self.politica,
        )

    def procesar(self) -> ProcesarEventosRiesgo:
        return ProcesarEventosRiesgo(self.eventos, self.atender(), self.reloj, self.politica)


def evento(
    id_: int,
    nivel: int,
    anterior: int | None,
    tipo: TipoEvento = TipoEvento.DESLIZAMIENTO,
    zona: str | None = ZONA,
    hace: timedelta = timedelta(seconds=3),
) -> EventoRiesgo:
    return EventoRiesgo(
        id_,
        AHORA - hace,
        "nodo1",
        zona,
        Nivel(nivel),
        None if anterior is None else Nivel(anterior),
        tipo,
        "inclinación +12° en 5 min",
    )


def test_los_fakes_cumplen_los_puertos() -> None:
    e = Escenario()
    repos: tuple[IRepoEventos, IRepoNodos, IRepoSuscriptores, IRepoAlertas, IConsultasMonitoreo] = (
        e.eventos,
        e.nodos,
        e.suscriptores,
        e.alertas,
        ConsultasMonitoreoMemoria(),
    )
    assert all(repos)


def test_peligro_avisa_primero_a_autoridades_y_luego_a_la_zona() -> None:
    e = Escenario()
    resultado = e.atender().ejecutar(evento(1, 2, 1))
    assert resultado.enviado and resultado.plantilla is Plantilla.PELIGRO
    assert e.canal.telefonos() == [AUTORIDAD, VECINO]
    assert "la escuela" in e.canal.enviados[0][2]
    assert e.alertas.estados() == [EstadoAlerta.EN_COLA, EstadoAlerta.EN_COLA]


def test_la_zona_sale_del_nodo_si_el_evento_no_la_trae() -> None:
    e = Escenario()
    assert e.atender().ejecutar(evento(1, 1, 0, zona=None)).aceptados == 2


def test_un_nodo_sin_zona_avisa_a_todas_las_zonas() -> None:
    e = Escenario()
    desconocido = EventoRiesgo(
        1, AHORA, "nodo9", None, Nivel.PELIGRO, Nivel.NORMAL, TipoEvento.INUNDACION
    )
    resultado = e.atender().ejecutar(desconocido)
    assert resultado.enviado and resultado.respaldo
    # Primero autoridades y luego ciudadanos, de cualquier zona.
    assert e.canal.telefonos() == [AUTORIDAD, VECINO, OTRA_ZONA]
    assert "nodo9" in e.canal.enviados[0][2]


def test_una_zona_sin_numeros_avisa_a_todas_las_zonas() -> None:
    e = Escenario()
    e.nodos.actualizar("nodo1", DatosNodo("Aloag", "Talud 1"))
    resultado = e.atender().ejecutar(evento(1, 2, 0, zona=None))
    assert resultado.respaldo and resultado.aceptados == 3
    assert "Aloag" in e.canal.enviados[0][2]


def test_una_zona_con_numeros_no_usa_el_respaldo() -> None:
    e = Escenario()
    resultado = e.atender().ejecutar(evento(1, 2, 0))
    assert not resultado.respaldo
    assert OTRA_ZONA not in e.canal.telefonos()


def test_sin_ningun_numero_registrado_no_envia_y_lo_informa() -> None:
    e = Escenario()
    e.suscriptores = RepoSuscriptoresMemoria()
    resultado = e.atender().ejecutar(evento(1, 2, 0))
    assert not resultado.enviado
    assert resultado.motivo == SIN_NUMEROS
    assert e.canal.enviados == [] and e.alertas.estados() == []


def test_nodo_offline_solo_llega_a_autoridades() -> None:
    e = Escenario()
    e.atender().ejecutar(evento(1, 1, 1, TipoEvento.NODO_OFFLINE))
    assert e.canal.telefonos() == [AUTORIDAD]


def test_reprocesar_un_evento_no_repite_mensajes() -> None:
    e = Escenario()
    atender = e.atender()
    atender.ejecutar(evento(1, 2, 1))
    atender.ejecutar(evento(1, 2, 1))
    assert len(e.canal.enviados) == 2


def test_la_espera_por_zona_evita_el_spam() -> None:
    e = Escenario()
    atender = e.atender()
    atender.ejecutar(evento(1, 1, 0))
    e.reloj.avanzar(timedelta(minutes=5))
    segundo = atender.ejecutar(evento(2, 1, 0, hace=timedelta(seconds=1)))
    assert not segundo.enviado
    assert len(e.canal.enviados) == 2


def test_un_numero_rechazado_o_el_canal_caido_quedan_como_fallidos() -> None:
    e = Escenario()
    e.canal = CanalAlertasMemoria(rechazar=[VECINO])
    resultado = e.atender().ejecutar(evento(1, 2, 1))
    assert (resultado.aceptados, resultado.fallidos) == (1, 1)
    e2 = Escenario()
    e2.canal = CanalAlertasMemoria(caido=True)
    resultado2 = e2.atender().ejecutar(evento(1, 2, 1))
    assert resultado2.fallidos == 2
    assert e2.alertas.estados() == [EstadoAlerta.FALLIDO, EstadoAlerta.FALLIDO]


def test_reintentar_reenvia_solo_los_fallidos() -> None:
    e = Escenario([evento(1, 2, 1)])
    e.canal = CanalAlertasMemoria(caido=True)
    e.atender().ejecutar(e.eventos.eventos[0])
    e.canal.caido = False
    reintentar = ReintentarAlertas(e.eventos, e.nodos, e.alertas, e.canal)
    assert reintentar.ejecutar(1) == 2
    assert e.alertas.estados() == [EstadoAlerta.EN_COLA, EstadoAlerta.EN_COLA]
    with pytest.raises(RecursoNoEncontrado):
        reintentar.ejecutar(99)


def test_el_procesador_avanza_su_cursor_y_no_repite_eventos() -> None:
    viejo = evento(1, 2, 0, hace=timedelta(hours=2))
    e = Escenario([viejo, evento(2, 1, 0), evento(3, 2, 1)])
    procesar = e.procesar()
    resultados = procesar.ejecutar()
    # El evento 1 es viejo: al arrancar solo se revisan los recientes.
    assert [r.evento_id for r in resultados] == [2, 3]
    assert procesar.cursor == 3
    assert procesar.ejecutar() == []
    e.eventos.eventos.append(evento(4, 0, 2))
    assert [r.plantilla for r in procesar.ejecutar()] == [Plantilla.FIN_ALERTA]


def test_resultados_y_acuses_del_gateway_actualizan_la_alerta() -> None:
    e = Escenario()
    e.atender().ejecutar(evento(1, 1, 0))
    envio_id = e.canal.enviados[0][0]
    registrar = RegistrarEstadoAlerta(e.alertas)
    assert registrar.por_resultado(envio_id, True, "wa-1", None) == 1
    assert registrar.por_acuse("wa-1", "leido") == 1
    assert registrar.por_acuse("wa-1", "desconocido") == 0
    assert e.alertas.estados()[0] is EstadoAlerta.ENTREGADO


def test_alta_por_whatsapp_con_zona_escrita_a_mano() -> None:
    e = Escenario()
    comando = AtenderComando(e.suscriptores, e.nodos, e.canal, e.ids)
    respuesta = comando.ejecutar("0991112222", "alta valle hermoso")
    assert respuesta is not None and respuesta.accion == "alta" and respuesta.zona == ZONA
    assert e.suscriptores.por_telefono("593991112222") is not None
    assert "Quedaste suscrito" in e.canal.enviados[-1][2]


def test_alta_con_zona_desconocida_responde_las_zonas_disponibles() -> None:
    e = Escenario()
    respuesta = AtenderComando(e.suscriptores, e.nodos, e.canal, e.ids).ejecutar(
        VECINO, "ALTA Quito"
    )
    assert respuesta is not None and respuesta.accion == "zona_desconocida"
    assert ZONA in respuesta.respuesta


def test_una_autoridad_que_escribe_alta_no_pierde_su_rol() -> None:
    e = Escenario()
    AtenderComando(e.suscriptores, e.nodos, e.canal, e.ids).ejecutar(
        AUTORIDAD, "ALTA Valle Hermoso"
    )
    guardado = e.suscriptores.por_telefono(AUTORIDAD)
    assert guardado is not None and guardado.rol is Rol.AUTORIDAD


def test_baja_desactiva_y_un_texto_comun_no_hace_nada() -> None:
    e = Escenario()
    comando = AtenderComando(e.suscriptores, e.nodos, e.canal, e.ids)
    assert comando.ejecutar(VECINO, "hola, ¿cómo están?") is None
    assert comando.ejecutar(VECINO, "BAJA") is not None
    assert e.suscriptores.activos(ZONA, Rol.CIUDADANO) == []
    # Un numero que no estaba suscrito no recibe respuesta.
    enviados = len(e.canal.enviados)
    assert comando.ejecutar("593990000009", "BAJA") is None
    assert len(e.canal.enviados) == enviados


def test_el_staff_registra_autoridades_solo_en_zonas_existentes() -> None:
    e = Escenario()
    gestionar = GestionarSuscriptores(e.suscriptores, e.nodos)
    creado = gestionar.crear(DatosSuscriptor("0997776666", "valle hermoso", "autoridad", "COE"))
    assert creado.rol is Rol.AUTORIDAD and creado.zona == ZONA
    with pytest.raises(DatosInvalidos):
        gestionar.crear(DatosSuscriptor("0997776665", "Quito"))
    with pytest.raises(DatosInvalidos):
        gestionar.crear(DatosSuscriptor("0997776665", ZONA, "alcalde"))
    assert creado.id is not None
    gestionar.eliminar(creado.id)
    with pytest.raises(RecursoNoEncontrado):
        gestionar.eliminar(creado.id)


def test_el_monitor_registra_nodo_offline_una_sola_vez() -> None:
    e = Escenario()
    e.nodos.nodos[0] = EstadoNodo(
        "nodo1", ZONA, ultima_lectura=AHORA - timedelta(seconds=120), nivel=Nivel.PRECAUCION
    )
    monitor = DetectarNodosSinSenal(e.nodos, e.eventos, e.reloj, timedelta(seconds=60))
    assert monitor.ejecutar() == ["nodo1"]
    registrado = e.eventos.registrados[0]
    assert registrado.tipo is TipoEvento.NODO_OFFLINE and registrado.fuente is Fuente.MONITOR
    assert registrado.nivel is Nivel.PRECAUCION


def test_evento_de_prueba_parte_del_nivel_actual_del_nodo() -> None:
    e = Escenario()
    crear = CrearEventoPrueba(e.eventos, e.nodos)
    crear.ejecutar(DatosEventoPrueba("nodo1", 2, "deslizamiento", "maqueta inclinada"))
    registrado = e.eventos.registrados[0]
    assert (registrado.nivel, registrado.nivel_anterior) == (Nivel.PELIGRO, Nivel.PRECAUCION)
    assert registrado.fuente is Fuente.PRUEBA
    with pytest.raises(RecursoNoEncontrado):
        crear.ejecutar(DatosEventoPrueba("nodo9", 1))


def test_consultas_del_dashboard() -> None:
    e = Escenario()
    assert ConsultarNodos(e.nodos, e.reloj, timedelta(seconds=60)).ejecutar()[0].en_linea
    consultas = ConsultasMonitoreoMemoria()
    serie = ConsultarLecturas(consultas, e.reloj).ejecutar(" nodo1 ", Rango.SEIS_HORAS)
    assert serie.cubeta_segundos == 72
    assert consultas.pedidas == [("nodo1", AHORA - timedelta(hours=6), 72)]
    ListarEventos(consultas).ejecutar(1000)
    assert consultas.limites == [100]
    with pytest.raises(DatosInvalidos):
        ConsultarLecturas(consultas, e.reloj).ejecutar("  ", Rango.UNA_HORA)


def test_importar_csv_con_encabezado_punto_y_coma_y_zona_por_defecto() -> None:
    e = Escenario()
    texto = (
        "Teléfono;Zona;Nombre;Rol\n"
        "0991112222;valle hermoso;Ana;autoridad\n"
        "+593 99 111 3333;;Luis;\n"
        "\n"
        f"{VECINO};Valle Hermoso;Vecino ascendido;autoridad\n"
    )
    resultado = ImportarSuscriptores(e.suscriptores, e.nodos).ejecutar(texto, ZONA)
    assert (resultado.nuevos, resultado.actualizados, resultado.total_errores) == (2, 1, 0)
    ana = e.suscriptores.por_telefono("593991112222")
    assert ana is not None and ana.rol is Rol.AUTORIDAD and ana.zona == ZONA
    luis = e.suscriptores.por_telefono("593991113333")
    assert luis is not None and luis.zona == ZONA and luis.rol is Rol.CIUDADANO
    vecino = e.suscriptores.por_telefono(VECINO)
    assert vecino is not None and vecino.rol is Rol.AUTORIDAD


def test_importar_csv_sin_encabezado_informa_cada_fila_con_error() -> None:
    e = Escenario()
    texto = (
        "0991114444,Valle Hermoso,Rosa\n"
        "12345,Valle Hermoso\n"
        "0991115555,Quito\n"
        "0991116666,Valle Hermoso,,alcalde\n"
        "0991114444,Valle Hermoso,Rosa otra vez\n"
        ",Valle Hermoso\n"
    )
    resultado = ImportarSuscriptores(e.suscriptores, e.nodos).ejecutar(texto)
    assert resultado.nuevos == 1
    assert [x.linea for x in resultado.errores] == [2, 3, 4, 5, 6]
    assert "repetido" in resultado.errores[3].motivo


def test_importar_csv_vacio_o_sin_zonas_es_un_error() -> None:
    e = Escenario()
    with pytest.raises(DatosInvalidos):
        ImportarSuscriptores(e.suscriptores, e.nodos).ejecutar("  \n")
    sin_zonas = ImportarSuscriptores(e.suscriptores, RepoNodosMemoria())
    with pytest.raises(DatosInvalidos):
        sin_zonas.ejecutar("0991117777,Valle Hermoso")
