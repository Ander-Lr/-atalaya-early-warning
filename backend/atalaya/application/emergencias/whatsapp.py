"""Conexion del numero de WhatsApp de la plataforma. Solo para staff."""

from atalaya.application.emergencias.puertos import EstadoConexion, IConexionWhatsApp
from atalaya.domain.emergencias.suscripcion import normalizar_telefono
from atalaya.domain.shared.errores import ServicioNoDisponible


class ConsultarWhatsApp:
    def __init__(self, conexion: IConexionWhatsApp) -> None:
        self._conexion = conexion

    def ejecutar(self) -> EstadoConexion:
        return self._conexion.estado()


class VincularWhatsApp:
    def __init__(self, conexion: IConexionWhatsApp) -> None:
        self._conexion = conexion

    def ejecutar(self, telefono: str) -> str | None:
        """El numero se normaliza igual que un suscriptor: 09... pasa a 5939..."""
        return self._conexion.solicitar_vinculacion(normalizar_telefono(telefono))


class NumeroDeInscripcion:
    """Numero al que el vecino escribe ALTA: el configurado o, si no hay, el vinculado."""

    def __init__(self, conexion: IConexionWhatsApp, configurado: str) -> None:
        self._conexion = conexion
        self._configurado = configurado

    def ejecutar(self) -> str | None:
        configurado = "".join(c for c in self._configurado if c.isdigit())
        if configurado:
            return configurado
        try:
            estado = self._conexion.estado()
        except ServicioNoDisponible:
            return None
        return estado.numero if estado.conectado else None


class CerrarSesionWhatsApp:
    def __init__(self, conexion: IConexionWhatsApp) -> None:
        self._conexion = conexion

    def ejecutar(self) -> None:
        self._conexion.cerrar_sesion()
