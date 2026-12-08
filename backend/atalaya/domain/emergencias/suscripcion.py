"""Suscripcion con consentimiento: el vecino escribe ALTA <zona> o BAJA por WhatsApp."""

import re
import unicodedata
from dataclasses import dataclass

from atalaya.domain.emergencias.politica import Rol
from atalaya.domain.shared.errores import DatosInvalidos

_NO_ALFANUMERICO = re.compile(r"[^A-Z0-9 ]")
PALABRAS_ALTA = {"ALTA", "SUSCRIBIR", "SUSCRIBIRME", "UNIRME"}
PALABRAS_BAJA = {"BAJA", "SALIR", "STOP"}
MAX_NOMBRE = 80


def normalizar(texto: str) -> str:
    """Sin tildes, en mayusculas y con espacios simples: 'valle  hermosó' -> 'VALLE HERMOSO'."""
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(_NO_ALFANUMERICO.sub(" ", sin_tildes.upper()).split())


@dataclass(frozen=True, slots=True)
class ComandoAlta:
    zona_escrita: str


@dataclass(frozen=True, slots=True)
class ComandoBaja:
    pass


Comando = ComandoAlta | ComandoBaja


def interpretar(texto: str) -> Comando | None:
    """El mensaje completo debe empezar con la palabra clave: 'quiero el alta' no cuenta."""
    palabras = normalizar(texto).split(" ")
    if not palabras or not palabras[0]:
        return None
    if palabras[0] in PALABRAS_BAJA and len(palabras) == 1:
        return ComandoBaja()
    if palabras[0] in PALABRAS_ALTA:
        return ComandoAlta(" ".join(palabras[1:]))
    return None


def buscar_zona(escrita: str, zonas: list[str]) -> str | None:
    """Devuelve la zona oficial que coincide, sin importar tildes ni mayusculas."""
    buscada = normalizar(escrita)
    if not buscada:
        return None
    for zona in zonas:
        if normalizar(zona) == buscada:
            return zona
    candidatas = [z for z in zonas if buscada in normalizar(z)]
    return candidatas[0] if len(candidatas) == 1 else None


def normalizar_telefono(texto: str) -> str:
    """Solo digitos, con codigo de pais: 0991234567 y +593 99 123 4567 dan 593991234567.
    """
    digitos = "".join(c for c in texto if c.isdigit())
    if len(digitos) == 10 and digitos.startswith("09"):
        digitos = "593" + digitos[1:]
    if not 11 <= len(digitos) <= 15:
        raise DatosInvalidos("El teléfono debe ser un móvil con código de país.", "telefono")
    if digitos.startswith("593") and not (digitos.startswith("5939") and len(digitos) == 12):
        raise DatosInvalidos("Los móviles de Ecuador tienen la forma 09XXXXXXXX.", "telefono")
    return digitos


@dataclass(frozen=True, slots=True)
class Suscriptor:
    id: int | None
    telefono: str
    zona: str
    rol: Rol = Rol.CIUDADANO
    nombre: str | None = None
    activo: bool = True

    def __post_init__(self) -> None:
        if not self.zona.strip():
            raise DatosInvalidos("Falta la zona.", "zona")
        if self.nombre and len(self.nombre) > MAX_NOMBRE:
            raise DatosInvalidos("El nombre es demasiado largo.", "nombre")
