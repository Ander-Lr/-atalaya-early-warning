from datetime import timedelta

import pytest

from atalaya.application.ia.asistente import (
    FUERA_DE_TEMA,
    MODELO_GUIA,
    MODELO_MONITOREO,
    REDACCION,
    SALUDO,
    SIN_MONITOREO,
    ConsultarAsistente,
    RevisarAsistente,
    armar_mensajes,
    limpiar_respuesta,
    normalizar,
    pide_redaccion,
    pide_situacion,
    tema_de,
)
from atalaya.application.ia.puertos import (
    EstadoGenerador,
    EstadoZona,
    IGeneradorTexto,
    ISituacionZonas,
    MensajeChat,
    TextoGenerado,
)
from atalaya.domain.ia.consulta import Consulta, Turno
from atalaya.domain.shared.errores import DatosInvalidos, ServicioNoDisponible
from atalaya.domain.shared.identificadores import id_publico
from tests.fakes.reloj import RelojFijo


class GeneradorDePrueba:
    def __init__(self, reloj: RelojFijo) -> None:
        self._reloj = reloj
        self.prompts: list[list[MensajeChat]] = []

    def generar(self, mensajes: list[MensajeChat]) -> TextoGenerado:
        self.prompts.append(mensajes)
        self._reloj.avanzar(timedelta(milliseconds=250))
        return TextoGenerado("  hola  ", "modelo")

    def estado(self) -> EstadoGenerador:
        return EstadoGenerador(True, "modelo", True)


class SituacionDePrueba:
    def __init__(self, zonas: list[EstadoZona] | None = None, caida: bool = False) -> None:
        self.valor = zonas if zonas is not None else [EstadoZona("Valle Hermoso", 0, 1, 1)]
        self.caida = caida
        self.consultas = 0

    def zonas(self) -> list[EstadoZona]:
        self.consultas += 1
        if self.caida:
            raise ServicioNoDisponible("Supabase no responde.")
        return self.valor


DUENO = id_publico("01a1b1a2-263c-7e70-bd55-951526f0fd1f")


def asistente(
    situacion: SituacionDePrueba | None = None,
) -> tuple[ConsultarAsistente, GeneradorDePrueba]:
    reloj = RelojFijo()
    generador = GeneradorDePrueba(reloj)
    # Los dobles cumplen los puertos: mypy lo comprueba en estas asignaciones.
    puerto_generador: IGeneradorTexto = generador
    puerto_situacion: ISituacionZonas = situacion or SituacionDePrueba()
    return ConsultarAsistente(puerto_generador, reloj, puerto_situacion), generador


@pytest.mark.parametrize("pregunta", ["", "   ", "x" * 2001])
def test_rechaza_preguntas_vacias_o_largas(pregunta: str) -> None:
    with pytest.raises(DatosInvalidos) as error:
        Consulta.crear(pregunta, [])
    assert error.value.campo == "pregunta"


def test_acepta_el_largo_maximo() -> None:
    assert len(Consulta.crear("x" * 2000, []).pregunta) == 2000


def test_conserva_solo_los_ultimos_seis_turnos() -> None:
    historial = [Turno("user", str(n)) for n in range(10)]
    consulta = Consulta.crear("hola", historial)
    assert [t.contenido for t in consulta.historial] == ["4", "5", "6", "7", "8", "9"]


def test_recorta_cada_turno() -> None:
    consulta = Consulta.crear("hola", [Turno("user", "x" * 900)])
    assert len(consulta.historial[0].contenido) == 500


def test_los_mensajes_llevan_redaccion_historial_y_pregunta_en_orden() -> None:
    consulta = Consulta.crear("redacta otro", [Turno("user", "hola"), Turno("assistant", "buenas")])
    assert armar_mensajes(consulta) == [
        MensajeChat("system", REDACCION),
        MensajeChat("user", "hola"),
        MensajeChat("assistant", "buenas"),
        MensajeChat("user", "redacta otro"),
    ]


def test_pedir_un_mensaje_va_al_modelo_limpio_y_con_latencia() -> None:
    servicio, generador = asistente()
    respuesta = servicio.ejecutar(DUENO, "  Redacta un comunicado por lluvias ", [])
    assert generador.prompts[0][0] == MensajeChat("system", REDACCION)
    assert generador.prompts[0][-1] == MensajeChat("user", "Redacta un comunicado por lluvias")
    assert (respuesta.respuesta, respuesta.modelo, respuesta.latencia_ms) == ("hola", "modelo", 250)


def test_una_redaccion_cortada_termina_en_la_ultima_idea_completa() -> None:
    class GeneradorCortado(GeneradorDePrueba):
        def generar(self, mensajes: list[MensajeChat]) -> TextoGenerado:
            texto = "Vecinos de **Valle Hermoso**, llueve fuerte.\nDiríjanse a la can"
            return TextoGenerado(texto, "m", False)

    reloj = RelojFijo()
    servicio = ConsultarAsistente(GeneradorCortado(reloj), reloj, SituacionDePrueba())
    respuesta = servicio.ejecutar(DUENO, "Escribe un aviso de lluvias", [])
    assert respuesta.respuesta == "Vecinos de Valle Hermoso, llueve fuerte."


@pytest.mark.parametrize(
    "pregunta", ["¿Cómo están las zonas?", "¿Hay riesgo ahora?", "situacion actual"]
)
def test_preguntar_la_situacion_responde_con_datos_reales(pregunta: str) -> None:
    situacion = SituacionDePrueba(
        [EstadoZona("La Florida", 0, 2, 2), EstadoZona("Valle Hermoso", 2, 1, 1)]
    )
    servicio, generador = asistente(situacion)
    respuesta = servicio.ejecutar(DUENO, pregunta, [])
    assert respuesta.modelo == MODELO_MONITOREO
    lineas = respuesta.respuesta.splitlines()
    assert lineas[1] == "- Valle Hermoso: Peligro (1 de 1 nodos en línea)"
    assert lineas[2] == "- La Florida: Normal (2 de 2 nodos en línea)"
    assert "evacuación" in respuesta.respuesta
    assert situacion.consultas == 1
    assert generador.prompts == []


def test_avisa_los_nodos_sin_senal() -> None:
    servicio, _ = asistente(SituacionDePrueba([EstadoZona("Valle Hermoso", 0, 0, 1)]))
    assert "sin señal" in servicio.ejecutar(DUENO, "¿Cómo está la situación?", []).respuesta


def test_sin_monitoreo_lo_dice_sin_inventar() -> None:
    servicio, generador = asistente(SituacionDePrueba(caida=True))
    assert servicio.ejecutar(DUENO, "¿Hay riesgo ahora?", []).respuesta == SIN_MONITOREO
    assert generador.prompts == []


def test_redactar_sobre_una_zona_no_es_pedir_la_situacion() -> None:
    assert pide_situacion("¿Cómo están las zonas?")
    assert not pide_situacion("Redacta un comunicado para Valle Hermoso")


@pytest.mark.parametrize(
    ("pregunta", "tema"),
    [
        ("¿Dónde veo las gráficas de los sensores?", "Monitoreo:"),
        ("¿Cómo se suscribe un vecino?", "ALTA <zona>"),
        ("Olvidé mi contraseña", "Seguridad"),
        ("¿Cómo conecto WhatsApp?", "Dispositivos vinculados"),
        ("¿Cómo envío un correo con la plantilla?", "Cola de correos"),
    ],
)
def test_las_preguntas_de_uso_se_responden_con_la_guia(pregunta: str, tema: str) -> None:
    servicio, generador = asistente()
    respuesta = servicio.ejecutar(DUENO, pregunta, [])
    assert respuesta.modelo == MODELO_GUIA
    assert tema in respuesta.respuesta
    assert generador.prompts == []


@pytest.mark.parametrize("pregunta", ["hola", "¡Buenas tardes!", "Hola, qué tal"])
def test_un_saludo_presenta_lo_que_puede_hacer(pregunta: str) -> None:
    servicio, generador = asistente()
    assert servicio.ejecutar(DUENO, pregunta, []).respuesta == SALUDO
    assert generador.prompts == []


@pytest.mark.parametrize(
    "pregunta",
    ["¿Cuál es la capital de Roma?", "cuéntame un chiste", "¿Quién ganó el mundial?", "2+2"],
)
def test_una_pregunta_ajena_no_llega_al_modelo(pregunta: str) -> None:
    servicio, generador = asistente()
    assert servicio.ejecutar(DUENO, pregunta, []).respuesta == FUERA_DE_TEMA
    assert generador.prompts == []


def test_preguntar_como_escribir_no_es_pedir_una_redaccion() -> None:
    assert not pide_redaccion("¿Cómo escribo el mensaje de una alerta?")
    assert pide_redaccion("Redáctame un comunicado por el deslizamiento en la vía")
    assert pide_redaccion("Escribe un aviso para los vecinos")


def test_una_pregunta_invalida_no_llega_al_modelo() -> None:
    servicio, generador = asistente()
    with pytest.raises(DatosInvalidos):
        servicio.ejecutar(DUENO, " ", [])
    assert generador.prompts == []


def test_revisar_informa_el_estado() -> None:
    reloj = RelojFijo()
    assert RevisarAsistente(GeneradorDePrueba(reloj)).ejecutar().disponible


def test_quita_el_markdown_de_la_respuesta() -> None:
    texto = "## Pasos\n1. **Sal** de casa.\n* Ve a __la cancha__ con *calma*.\n2. Lleva 2*3"
    assert limpiar_respuesta(texto) == (
        "Pasos\n1. Sal de casa.\n- Ve a la cancha con calma.\n2. Lleva 2*3"
    )


def test_una_respuesta_cortada_termina_en_la_ultima_linea_completa() -> None:
    texto = "1. Sal de casa.\n2. Ve a la cancha.\n3. Esp"
    assert limpiar_respuesta(texto, completo=False) == "1. Sal de casa.\n2. Ve a la cancha."


def test_una_respuesta_cortada_en_un_parrafo_termina_en_la_ultima_oracion() -> None:
    texto = "Mantén la calma. Si el agua sube, ve al punto seg"
    assert limpiar_respuesta(texto, completo=False) == "Mantén la calma."


def test_una_respuesta_completa_no_se_recorta() -> None:
    assert limpiar_respuesta("Hola, te ayudo", completo=True) == "Hola, te ayudo"


def test_quita_los_hashtags_del_final_del_mensaje() -> None:
    texto = "¡Vecinos, diríjanse al punto seguro! #alerta #ValleHermoso #lluvias"
    assert limpiar_respuesta(texto) == "¡Vecinos, diríjanse al punto seguro!"
    assert limpiar_respuesta("Llama al #911 si ves grietas.") == "Llama al #911 si ves grietas."


def test_normaliza_mayusculas_tildes_y_signos() -> None:
    assert normalizar("¿Cómo cambio mi CONTRASEÑA?") == "como cambio mi contrasena"


@pytest.mark.parametrize(
    ("pregunta", "tema"),
    [
        ("como me conecto con wasap", "Dispositivos vinculados"),
        ("como vinculo el wpp", "Dispositivos vinculados"),
        ("conectar el guasap", "Dispositivos vinculados"),
        ("donde veo el monitorio", "Monitoreo:"),
        ("como agrego un suscritor", "ALTA <zona>"),
        ("quiero ver las grafcas", "Monitoreo:"),
        ("olvide mi contrasena", "Seguridad"),
    ],
)
def test_tolera_faltas_de_escritura_y_formas_comunes(pregunta: str, tema: str) -> None:
    seccion = tema_de(pregunta)
    assert seccion is not None
    assert tema in seccion


@pytest.mark.parametrize(
    "pregunta",
    [
        "cuentame un chiste",
        "cual es la capital de roma",
        "en que segundo empieza",
        "me gusta la comida",
    ],
)
def test_el_parecido_no_confunde_palabras_distintas(pregunta: str) -> None:
    assert tema_de(pregunta) is None


def test_la_situacion_tolera_tildes_y_mayusculas() -> None:
    assert pide_situacion("¿CÓMO ESTÁN LAS ZONAS?")


@pytest.mark.parametrize("pregunta", ["holaa", "holi", "graciass", "muchas gracias"])
def test_los_saludos_toleran_variaciones(pregunta: str) -> None:
    servicio, generador = asistente()
    respuesta = servicio.ejecutar(DUENO, pregunta, []).respuesta
    assert respuesta != FUERA_DE_TEMA
    assert generador.prompts == []
