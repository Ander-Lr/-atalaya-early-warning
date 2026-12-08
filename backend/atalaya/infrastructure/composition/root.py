"""Raiz de composicion: el unico lugar donde se instancian adaptadores."""

from django.conf import settings

from atalaya.application.shared.puertos import (
    IAleatorio,
    IGeneradorIds,
    IReloj,
    IUnidadDeTrabajo,
)
from atalaya.application.shared.salud import ComprobarSalud
from atalaya.infrastructure.adapters.sistema.aleatorio import AleatorioSeguro
from atalaya.infrastructure.adapters.sistema.ids import GeneradorUuid7
from atalaya.infrastructure.adapters.sistema.reloj import RelojSistema
from atalaya.infrastructure.adapters.sistema.salud import ComprobadorBaseDatos, ComprobadorCache
from atalaya.infrastructure.persistence.unidad_de_trabajo import UnidadDeTrabajoDjango


class ContenedorRaiz:
    def reloj(self) -> IReloj:
        return RelojSistema()

    def generador_ids(self) -> IGeneradorIds:
        return GeneradorUuid7()

    def aleatorio(self) -> IAleatorio:
        return AleatorioSeguro()

    def unidad_de_trabajo(self) -> IUnidadDeTrabajo:
        return UnidadDeTrabajoDjango()

    def comprobar_salud(self) -> ComprobarSalud:
        return ComprobarSalud(
            [ComprobadorBaseDatos(), ComprobadorCache()],
            settings.API_VERSION,
        )


contenedor = ContenedorRaiz()
