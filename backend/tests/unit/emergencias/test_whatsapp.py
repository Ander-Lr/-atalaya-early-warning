"""Numero de inscripcion: el configurado manda; si no hay, el vinculado."""

from atalaya.application.emergencias.puertos import EstadoConexion
from atalaya.application.emergencias.whatsapp import NumeroDeInscripcion
from atalaya.domain.shared.errores import ServicioNoDisponible


class ConexionDePrueba:
    def __init__(self, estado: EstadoConexion | None) -> None:
        self._estado = estado

    def estado(self) -> EstadoConexion:
        if self._estado is None:
            raise ServicioNoDisponible("Gateway caido.")
        return self._estado

    def solicitar_vinculacion(self, telefono: str) -> str | None:
        return None

    def cerrar_sesion(self) -> None:
        return None


VINCULADO = EstadoConexion(conectado=True, numero="593991112222")


def test_sin_configurar_usa_el_numero_vinculado() -> None:
    assert NumeroDeInscripcion(ConexionDePrueba(VINCULADO), "").ejecutar() == "593991112222"


def test_el_numero_configurado_tiene_prioridad() -> None:
    caso = NumeroDeInscripcion(ConexionDePrueba(VINCULADO), "+593 99 333 4444")
    assert caso.ejecutar() == "593993334444"


def test_sin_vincular_no_hay_numero() -> None:
    desconectado = EstadoConexion(conectado=False, qr="2@abc")
    assert NumeroDeInscripcion(ConexionDePrueba(desconectado), "").ejecutar() is None


def test_con_el_gateway_caido_no_hay_numero() -> None:
    assert NumeroDeInscripcion(ConexionDePrueba(None), "").ejecutar() is None
