"""ISituacionZonas sobre el monitoreo de emergencias: agrupa los nodos por zona."""

from atalaya.application.emergencias.monitoreo import ConsultarNodos
from atalaya.application.ia.puertos import EstadoZona


class SituacionDesdeMonitoreo:
    def __init__(self, consultar_nodos: ConsultarNodos) -> None:
        self._consultar_nodos = consultar_nodos

    def zonas(self) -> list[EstadoZona]:
        por_zona: dict[str, EstadoZona] = {}
        for vista in self._consultar_nodos.ejecutar():
            previo = por_zona.get(vista.estado.zona, EstadoZona(vista.estado.zona, 0, 0, 0))
            por_zona[vista.estado.zona] = EstadoZona(
                previo.zona,
                max(previo.nivel, int(vista.estado.nivel)),
                previo.nodos_en_linea + int(vista.en_linea),
                previo.nodos_total + 1,
            )
        return list(por_zona.values())
