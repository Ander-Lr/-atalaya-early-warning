"""Contenedor del modulo de emergencias.

Nodos, eventos, suscriptores y alertas viven en la base propia de Atalaya.
Las lecturas de los sensores vienen de Supabase (lecturas_sensores): sin
SUPABASE_URL y SUPABASE_SERVICE_KEY (backend/.env.supabase) lo que las necesita
responde 'no configurado'. El canal y la conexion de WhatsApp siguen a
CANAL_MENSAJERIA.
"""

from datetime import timedelta

from django.conf import settings

from atalaya.application.emergencias.alertas import (
    AtenderEvento,
    ProcesarEventosRiesgo,
    RegistrarEstadoAlerta,
    ReintentarAlertas,
)
from atalaya.application.emergencias.monitoreo import (
    ConsultarLecturas,
    ConsultarNodos,
    CrearEventoPrueba,
    DetectarNodosSinSenal,
    GestionarNodos,
    ListarEventos,
    ListarZonas,
    ResumirAlertas,
)
from atalaya.application.emergencias.motor import DetectarCambiosDeRiesgo
from atalaya.application.emergencias.puertos import (
    ICanalAlertas,
    IConexionWhatsApp,
    IFuenteLecturas,
)
from atalaya.application.emergencias.suscripciones import (
    AtenderComando,
    GestionarSuscriptores,
    ImportarSuscriptores,
)
from atalaya.application.emergencias.whatsapp import (
    CerrarSesionWhatsApp,
    ConsultarWhatsApp,
    NumeroDeInscripcion,
    VincularWhatsApp,
)
from atalaya.domain.emergencias.politica import PoliticaAlertas
from atalaya.infrastructure.adapters.mensajeria.alertas import (
    CanalAlertasFalso,
    CanalAlertasWhatsApp,
    ConexionFalsa,
)
from atalaya.infrastructure.adapters.mensajeria.whatsapp import ConexionWhatsApp
from atalaya.infrastructure.adapters.supabase.cliente import ClienteSupabase
from atalaya.infrastructure.adapters.supabase.lecturas import FuenteLecturasSupabase
from atalaya.infrastructure.adapters.supabase.no_configurado import SupabaseNoConfigurado
from atalaya.infrastructure.composition.root import contenedor as raiz
from atalaya.infrastructure.persistence.emergencias.repositorios import (
    ConsultasMonitoreoDjango,
    RepoAlertasDjango,
    RepoEventosDjango,
    RepoNodosDjango,
    RepoSuscriptoresDjango,
)


class ContenedorEmergencias:
    @property
    def configurado(self) -> bool:
        return bool(settings.SUPABASE_URL and settings.SUPABASE_SERVICE_KEY)

    @property
    def numero_whatsapp(self) -> str:
        return str(settings.EMERGENCIAS_NUMERO_WHATSAPP)

    def _cliente(self) -> ClienteSupabase:
        return ClienteSupabase(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)

    def fuente(self) -> IFuenteLecturas:
        if not self.configurado:
            return SupabaseNoConfigurado()  # type: ignore[return-value]
        return FuenteLecturasSupabase(self._cliente())

    def eventos(self) -> RepoEventosDjango:
        return RepoEventosDjango(raiz.reloj())

    def nodos(self) -> RepoNodosDjango:
        return RepoNodosDjango(self.fuente() if self.configurado else None, raiz.reloj())

    def suscriptores(self) -> RepoSuscriptoresDjango:
        return RepoSuscriptoresDjango(raiz.reloj())

    def consultas(self) -> ConsultasMonitoreoDjango:
        return ConsultasMonitoreoDjango(self.fuente())

    def alertas(self) -> RepoAlertasDjango:
        return RepoAlertasDjango(raiz.reloj())

    def canal(self) -> ICanalAlertas:
        if settings.CANAL_MENSAJERIA == "whatsapp":
            return CanalAlertasWhatsApp()
        return CanalAlertasFalso()

    def conexion(self) -> IConexionWhatsApp:
        if settings.CANAL_MENSAJERIA == "whatsapp":
            return ConexionWhatsApp()
        return ConexionFalsa()

    def politica(self) -> PoliticaAlertas:
        return PoliticaAlertas(
            settings.EMERGENCIAS_ESPERA_MINUTOS, settings.EMERGENCIAS_ANTIGUEDAD_MINUTOS
        )

    def umbral_sin_senal(self) -> timedelta:
        return timedelta(seconds=settings.NODO_SIN_SENAL_SEGUNDOS)

    # Trabajadores
    def procesar_eventos(self) -> ProcesarEventosRiesgo:
        """Una sola instancia por proceso: guarda el cursor del ultimo evento."""
        atender = AtenderEvento(
            self.nodos(),
            self.suscriptores(),
            self.alertas(),
            self.canal(),
            raiz.generador_ids(),
            raiz.reloj(),
            self.politica(),
        )
        return ProcesarEventosRiesgo(self.eventos(), atender, raiz.reloj(), self.politica())

    def detectar_cambios(self) -> DetectarCambiosDeRiesgo:
        """Una sola instancia por proceso: guarda el cursor y la ventana de cada nodo."""
        return DetectarCambiosDeRiesgo(self.fuente(), self.nodos(), self.eventos(), raiz.reloj())

    def detectar_nodos_sin_senal(self) -> DetectarNodosSinSenal:
        return DetectarNodosSinSenal(
            self.nodos(), self.eventos(), raiz.reloj(), self.umbral_sin_senal()
        )

    # Webhooks del gateway
    def atender_comando(self) -> AtenderComando:
        return AtenderComando(self.suscriptores(), self.nodos(), self.canal(), raiz.generador_ids())

    def registrar_estado(self) -> RegistrarEstadoAlerta:
        return RegistrarEstadoAlerta(self.alertas())

    # API del dashboard
    def consultar_nodos(self) -> ConsultarNodos:
        return ConsultarNodos(self.nodos(), raiz.reloj(), self.umbral_sin_senal())

    def consultar_lecturas(self) -> ConsultarLecturas:
        return ConsultarLecturas(self.consultas(), raiz.reloj())

    def listar_eventos(self) -> ListarEventos:
        return ListarEventos(self.consultas())

    def resumir_alertas(self) -> ResumirAlertas:
        return ResumirAlertas(self.consultas())

    def gestionar_nodos(self) -> GestionarNodos:
        return GestionarNodos(self.nodos())

    def listar_zonas(self) -> ListarZonas:
        return ListarZonas(self.nodos())

    def gestionar_suscriptores(self) -> GestionarSuscriptores:
        return GestionarSuscriptores(self.suscriptores(), self.nodos())

    def importar_suscriptores(self) -> ImportarSuscriptores:
        return ImportarSuscriptores(self.suscriptores(), self.nodos())

    def crear_evento_prueba(self) -> CrearEventoPrueba:
        return CrearEventoPrueba(self.eventos(), self.nodos())

    def reintentar_alertas(self) -> ReintentarAlertas:
        return ReintentarAlertas(self.eventos(), self.nodos(), self.alertas(), self.canal())

    # Numero de WhatsApp de la plataforma (staff)
    def consultar_whatsapp(self) -> ConsultarWhatsApp:
        return ConsultarWhatsApp(self.conexion())

    def vincular_whatsapp(self) -> VincularWhatsApp:
        return VincularWhatsApp(self.conexion())

    def numero_de_inscripcion(self) -> NumeroDeInscripcion:
        return NumeroDeInscripcion(self.conexion(), self.numero_whatsapp)

    def cerrar_sesion_whatsapp(self) -> CerrarSesionWhatsApp:
        return CerrarSesionWhatsApp(self.conexion())


contenedor_emergencias = ContenedorEmergencias()
