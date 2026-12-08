"""Base de toda vista v1: autenticacion, limites, errores y validacion de entrada."""

from collections.abc import Callable
from typing import Any

from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import JSONRenderer
from rest_framework.request import Request
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication

from atalaya.domain.shared.errores import DatosInvalidos, NoAutenticado
from atalaya.domain.shared.identificadores import IdPublico, id_publico
from atalaya.interfaces.http.shared.limites import LimiteAnonimo, LimiteUsuario
from atalaya.interfaces.http.shared.problemas import manejar_excepcion


class VistaApi(APIView):
    """Exige JWT por defecto; una vista publica debe declararlo a proposito."""

    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    throttle_classes = [LimiteAnonimo, LimiteUsuario]
    renderer_classes = [JSONRenderer]

    def get_exception_handler(self) -> Callable[..., Any]:
        return manejar_excepcion


def cuenta_actual(request: Request) -> IdPublico:
    """Identificador publico del token. Un JWT sin public_id no sirve en la v1."""
    claim = request.auth.get("public_id") if request.auth else None
    if not claim:
        raise NoAutenticado("Inicia sesión en la API v1.")
    try:
        return id_publico(str(claim))
    except DatosInvalidos as error:
        raise NoAutenticado("El token no es válido.") from error


def validar(clase: type[serializers.Serializer], datos: Any) -> dict[str, Any]:
    """Valida el formato de la entrada; un error responde 422 en problem+json."""
    entrada = clase(data=datos)
    entrada.is_valid(raise_exception=True)
    return dict(entrada.validated_data)
