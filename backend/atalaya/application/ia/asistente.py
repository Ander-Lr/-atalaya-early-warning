"""Asistente: guia de Atalaya, estado de las zonas y redaccion de comunicados con IA."""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

from atalaya.application.ia.puertos import (
    EstadoGenerador,
    EstadoZona,
    IGeneradorTexto,
    ISituacionZonas,
    MensajeChat,
)
from atalaya.application.shared.puertos import IReloj
from atalaya.domain.ia.consulta import Consulta, Turno
from atalaya.domain.shared.errores import ServicioNoDisponible
from atalaya.domain.shared.identificadores import IdPublico

REDACCION = """Eres el redactor de comunicados de Atalaya, un sistema comunitario de alerta \
temprana de deslizamientos e inundaciones en Ecuador.
Escribe SOLO el texto del comunicado para WhatsApp, en español, listo para copiar: sin \
títulos, sin explicaciones, sin Markdown y sin hashtags. Máximo 70 palabras.
Usa un tono claro, calmado y directo. Incluye qué pasa, qué debe hacer la persona y que \
siga las indicaciones de las autoridades. No inventes datos, horas ni lugares que no te den. \
Si te dan una zona, un punto seguro o una ruta, úsalos tal cual. Máximo un emoji."""

# Guia de uso: estas preguntas se responden con el texto tal cual.
# El modelo solo redacta comunicados; un modelo pequeno inventa pasos y datos.
SECCIONES: tuple[tuple[tuple[str, ...], str], ...] = (
    (
        (
            "monitor",
            "grafic",
            "lectura",
            "sensor",
            "nodo",
            "maqueta",
            "inclin",
            "lluvia",
            "humedad",
            "suelo",
            "temperatur",
        ),
        """Monitoreo:
1. Entra a Monitoreo. Arriba ves los nodos en línea, el nivel más alto y las alertas del día.
2. Cada tarjeta es un nodo: zona, nivel (Normal, Precaución o Peligro) y su última lectura.
3. Elige un nodo y un rango (15 min a 7 días) para ver inclinación, humedad del suelo, \
lluvia, temperatura y humedad del aire.
4. Abajo están los eventos de riesgo y cuántos WhatsApp salieron por cada uno.
Los datos llegan del nodo por MQTT: su modelo de IA diagnostica cada lectura y la guarda \
en Supabase. Atalaya confirma los cambios de nivel y la pantalla se actualiza sola.""",
    ),
    (
        (
            "alert",
            "suscrib",
            "suscript",
            "alta",
            "baja",
            "vecino",
            "ciudadan",
            "autoridad",
            "evento",
            "prueba",
            "reintent",
            "evacu",
        ),
        """Alertas de emergencia:
- Los vecinos se suscriben escribiendo ALTA <zona> al WhatsApp de Atalaya, o escaneando el \
QR de su zona en Alertas de emergencia. Con BAJA dejan de recibir avisos.
- El personal staff también puede agregar suscriptores como ciudadano o autoridad.
- Cuando un nodo cambia de nivel, Atalaya avisa primero a las autoridades y luego a los \
vecinos de la zona, con el punto seguro y la ruta de evacuación.
- Para no saturar, el mismo aviso no se repite en 15 minutos, salvo que el riesgo suba a \
Peligro. Si un nodo deja de transmitir, solo se avisa a las autoridades.
- Con "Evento de prueba" se ensaya el flujo completo; los envíos fallidos se pueden reintentar.""",
    ),
    (
        (
            "segurid",
            "contrasen",
            "clave",
            "doble factor",
            "mfa",
            "totp",
            "google",
            "sesion",
            "mi cuenta",
            "registr",
            "verific",
        ),
        """Cuenta y seguridad:
- Registro con nombre, correo y contraseña de al menos 8 caracteres; luego se verifica el correo \
con un código de 6 dígitos.
- También se puede entrar con Google.
- El doble factor con Google Authenticator es obligatorio para todas las cuentas.
- En Seguridad se cambia la contraseña; al hacerlo se cierran las sesiones abiertas.""",
    ),
    (
        ("whatsapp", "vincul", "conect", "qr", "numero"),
        """WhatsApp:
- El número de WhatsApp es de toda la plataforma y lo vincula una cuenta staff.
- En Conectar WhatsApp se escribe el número con código de país y se pide un código de 8 \
caracteres, que se escribe en el teléfono en WhatsApp, Dispositivos vinculados.
- Ese número envía las alertas y recibe los mensajes ALTA y BAJA de los vecinos.""",
    ),
    (
        ("correo", "notific", "email", "cola"),
        """Notificaciones por correo:
- En Notificaciones el personal staff envía correos con la plantilla de Atalaya, por ejemplo \
un informe a las autoridades.
- En Cola de correos se ve lo pendiente y se puede pausar, reanudar o reintentar.""",
    ),
)

TEMAS = """Puedo ayudarte con:
1. Leer el monitoreo de los nodos y sus gráficas.
2. Ver cómo están las zonas ahora mismo, por ejemplo: "¿Cómo están las zonas?".
3. Las alertas por WhatsApp: suscriptores, ALTA y BAJA, y eventos de prueba.
4. Conectar el WhatsApp de la plataforma y enviar correos.
5. Tu cuenta y la seguridad.
6. Redactar un comunicado preventivo, por ejemplo: \
"Redacta un comunicado por lluvias fuertes en Valle Hermoso"."""

SALUDO = f"¡Hola! Soy el asistente de Atalaya.\n{TEMAS}"
AGRADECIMIENTO = "¡Con gusto! Si necesitas algo más de Atalaya, aquí estoy."
FUERA_DE_TEMA = f"Solo puedo ayudarte con Atalaya y la prevención de riesgos.\n{TEMAS}"
SIN_MONITOREO = "El monitoreo todavía no está disponible: revisa la conexión con Supabase."
SIN_NODOS = "Todavía no hay nodos registrados."

SALUDOS = (
    "hola",
    "holi",
    "buenas",
    "buenos dias",
    "buenas tardes",
    "buenas noches",
    "hey",
    "saludos",
    "que tal",
)
GRACIAS = ("gracias", "muchas gracias", "ok gracias", "genial", "perfecto", "listo")
PIDE_SITUACION = (
    "como esta",
    "como estan",
    "situacion",
    "estado actual",
    "hay riesgo",
    "nivel actual",
    "hay alerta",
    "riesgo ahora",
    "estado de las zonas",
    "estado de la zona",
)

PIDE_REDACCION = (
    "redact",
    "escrib",
    "comunicado",
    "crea un mensaje",
    "hazme un mensaje",
    "genera un mensaje",
    "mensaje para",
    "texto para",
    "aviso para",
    "anuncio",
)

MODELO_GUIA = "Guía de Atalaya"
MODELO_MONITOREO = "Monitoreo en vivo"
NOMBRES_NIVEL = {0: "Normal", 1: "Precaución", 2: "Peligro"}

# Formas comunes de escribir WhatsApp. Las claves ya estan normalizadas.
SINONIMOS = {
    nombre: "whatsapp"
    for nombre in (
        "wasap",
        "wassap",
        "wasa",
        "wsp",
        "wpp",
        "whats",
        "whatsap",
        "watsap",
        "watsapp",
        "guasap",
        "guasa",
        "wapp",
        "wasapp",
        "whasapp",
        "whatapp",
        "whatssap",
    )
}
# Parecido minimo para aceptar una palabra mal escrita. Con 0.82 se aceptan errores
# como "monitoreo" escrito "monitorio" y se descartan palabras distintas como "segundo".
# Solo se compara por parecido con claves de 6 letras o mas: en las cortas, una letra
# distinta ya cambia la palabra ("cuenta" y "cuesta").
PARECIDO_MINIMO = 0.82
LARGO_MINIMO_PARECIDO = 6


def normalizar(texto: str) -> str:
    """Minusculas, sin tildes, sin eñe ni signos: '¿Cómo me conecto?' -> 'como me conecto'."""
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )
    return " ".join(re.sub(r"[^a-z0-9ñ ]+", " ", sin_tildes).split())


def _palabras(texto: str) -> list[str]:
    return [SINONIMOS.get(palabra, palabra) for palabra in normalizar(texto).split()]


def _coincide(palabra: str, clave: str) -> bool:
    """Prefijo exacto, o parecido suficiente si la clave es larga (tolera faltas)."""
    if palabra.startswith(clave):
        return True
    if len(clave) < LARGO_MINIMO_PARECIDO or len(palabra) < LARGO_MINIMO_PARECIDO - 1:
        return False
    return SequenceMatcher(None, palabra[: len(clave)], clave).ratio() >= PARECIDO_MINIMO


def menciones(texto: str, claves: tuple[str, ...]) -> int:
    """Cuantas claves aparecen en el texto. Las de varias palabras se buscan como frase."""
    palabras = _palabras(texto)
    frase = " ".join(palabras)
    return sum(
        (f" {clave} " in f" {frase} ")
        if " " in clave
        else any(_coincide(palabra, clave) for palabra in palabras)
        for clave in claves
    )


def pide_redaccion(pregunta: str) -> bool:
    pregunta_como = "como" in _palabras(pregunta)
    return menciones(pregunta, PIDE_REDACCION) > 0 and not pregunta_como


def pide_situacion(pregunta: str) -> bool:
    return menciones(pregunta, PIDE_SITUACION) > 0


def tema_de(pregunta: str) -> str | None:
    """Seccion de la guia que responde la pregunta, o None si no trata de la plataforma."""
    puntajes = [(menciones(pregunta, claves), seccion) for claves, seccion in SECCIONES]
    mejor = max(puntaje for puntaje, _ in puntajes)
    if mejor == 0:
        return None
    return next(seccion for puntaje, seccion in puntajes if puntaje == mejor)


def es_cortesia(pregunta: str, frases: tuple[str, ...]) -> bool:
    """Un saludo o agradecimiento corto, sin otra pregunta."""
    texto = " ".join(_palabras(pregunta))
    if len(texto.split()) > 4:
        return False
    return any(
        texto.startswith(frase) or SequenceMatcher(None, texto, frase).ratio() >= 0.8
        for frase in frases
    )


def texto_situacion(zonas: list[EstadoZona]) -> str:
    """Resumen fijo, sin modelo: con datos de riesgo no se improvisa."""
    if not zonas:
        return SIN_NODOS
    lineas = [
        f"- {z.zona}: {NOMBRES_NIVEL.get(z.nivel, 'Normal')} "
        f"({z.nodos_en_linea} de {z.nodos_total} nodos en línea)"
        for z in sorted(zonas, key=lambda z: (-z.nivel, z.zona))
    ]
    texto = "Estado actual de las zonas:\n" + "\n".join(lineas)
    if any(z.nivel >= 2 for z in zonas):
        texto += "\nHay zonas en Peligro: revisa Monitoreo y sigue el protocolo de evacuación."
    elif any(z.nodos_en_linea < z.nodos_total for z in zonas):
        texto += "\nHay nodos sin señal: conviene revisarlos en campo."
    return texto


# Marcas de Markdown que un modelo pequeno agrega aunque se le pida texto simple.
_NEGRITA = re.compile(r"(\*\*|__)(.+?)\1")
_CURSIVA = re.compile(r"(?<![\w*])\*(?!\s)([^*\n]+?)\*(?!\w)")
_TITULO = re.compile(r"^\s{0,3}#{1,6}\s+", re.MULTILINE)
_VINETA = re.compile(r"^(\s*)[*+]\s+", re.MULTILINE)
_HASHTAGS_FINALES = re.compile(r"(?:\s+#[\wÀ-ſ]+)+\s*$")
_FIN_DE_IDEA = (".", "!", "?", ":", ")")


def limpiar_respuesta(texto: str, completo: bool = True) -> str:
    """Quita el Markdown y, si el modelo corto a mitad, termina en la ultima idea completa."""
    limpio = _NEGRITA.sub(r"\2", texto)
    limpio = _CURSIVA.sub(r"\1", limpio)
    limpio = _TITULO.sub("", limpio)
    limpio = _VINETA.sub(r"\1- ", limpio).strip()
    limpio = _HASHTAGS_FINALES.sub("", limpio).strip()
    if completo or not limpio:
        return limpio
    lineas = limpio.split("\n")
    if len(lineas) > 1:
        # La ultima linea quedo a medias: se descarta entera.
        return "\n".join(lineas[:-1]).rstrip()
    corte = max(limpio.rfind(signo) for signo in _FIN_DE_IDEA)
    return limpio[: corte + 1] if corte > 0 else limpio


def armar_mensajes(consulta: Consulta) -> list[MensajeChat]:
    # Las instrucciones van en su propio rol: en un solo texto, un modelo
    # pequeno las confunde con la pregunta y responde cosas como "SI.".
    mensajes = [MensajeChat("system", REDACCION)]
    mensajes += [MensajeChat(turno.rol, turno.contenido) for turno in consulta.historial]
    mensajes.append(MensajeChat("user", consulta.pregunta))
    return mensajes


@dataclass(frozen=True, slots=True)
class RespuestaAsistente:
    respuesta: str
    modelo: str
    latencia_ms: int


class ConsultarAsistente:
    """Decide quien responde. El modelo solo redacta comunicados: en lo demas inventa."""

    def __init__(
        self, generador: IGeneradorTexto, reloj: IReloj, situacion: ISituacionZonas
    ) -> None:
        self._generador = generador
        self._reloj = reloj
        self._situacion = situacion

    def ejecutar(
        self, owner_id: IdPublico, pregunta: str, historial: list[Turno]
    ) -> RespuestaAsistente:
        consulta = Consulta.crear(pregunta, historial)
        texto = consulta.pregunta
        if pide_redaccion(texto):
            return self._redactar(consulta)
        if pide_situacion(texto):
            return RespuestaAsistente(self._resumen(), MODELO_MONITOREO, 0)
        seccion = tema_de(texto)
        if seccion is not None:
            return RespuestaAsistente(seccion, MODELO_GUIA, 0)
        if es_cortesia(texto, GRACIAS):
            return RespuestaAsistente(AGRADECIMIENTO, MODELO_GUIA, 0)
        if es_cortesia(texto, SALUDOS):
            return RespuestaAsistente(SALUDO, MODELO_GUIA, 0)
        return RespuestaAsistente(FUERA_DE_TEMA, MODELO_GUIA, 0)

    def _resumen(self) -> str:
        try:
            return texto_situacion(self._situacion.zonas())
        except ServicioNoDisponible:
            return SIN_MONITOREO

    def _redactar(self, consulta: Consulta) -> RespuestaAsistente:
        inicio = self._reloj.ahora()
        generado = self._generador.generar(armar_mensajes(consulta))
        latencia = self._reloj.ahora() - inicio
        return RespuestaAsistente(
            limpiar_respuesta(generado.texto, generado.completo),
            generado.modelo,
            round(latencia.total_seconds() * 1000),
        )


class RevisarAsistente:
    def __init__(self, generador: IGeneradorTexto) -> None:
        self._generador = generador

    def ejecutar(self) -> EstadoGenerador:
        return self._generador.estado()
