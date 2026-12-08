"""Contenedor del modulo de IA."""

from django.conf import settings

from atalaya.application.ia.asistente import ConsultarAsistente, RevisarAsistente
from atalaya.application.ia.puertos import IGeneradorTexto
from atalaya.infrastructure.adapters.ia.falso import GeneradorFalso
from atalaya.infrastructure.adapters.ia.ollama import GeneradorOllama
from atalaya.infrastructure.adapters.ia.situacion import SituacionDesdeMonitoreo
from atalaya.infrastructure.composition.emergencias import contenedor_emergencias
from atalaya.infrastructure.composition.root import contenedor as raiz


class ContenedorIa:
    def _generador(self) -> IGeneradorTexto:
        if settings.GENERADOR_TEXTO == "fake":
            return GeneradorFalso()
        return GeneradorOllama(
            settings.OLLAMA_URL, settings.OLLAMA_MODEL, settings.OLLAMA_TIMEOUT_SECONDS
        )

    def consultar(self) -> ConsultarAsistente:
        situacion = SituacionDesdeMonitoreo(contenedor_emergencias.consultar_nodos())
        return ConsultarAsistente(self._generador(), raiz.reloj(), situacion)

    def revisar(self) -> RevisarAsistente:
        return RevisarAsistente(self._generador())


contenedor_ia = ContenedorIa()
