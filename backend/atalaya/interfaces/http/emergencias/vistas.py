"""Dashboard IoT y alertas de emergencia: /api/v1/monitoreo/... y /api/v1/emergencias/...

Los datos de los sensores son publicos de la red de alerta: no pertenecen a un
usuario, asi que cualquier cuenta con sesion los lee. Suscriptores, eventos de
prueba y reintentos son solo para staff (los telefonos son datos personales).
"""

from typing import Any

from rest_framework import serializers
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAdminUser
from rest_framework.request import Request
from rest_framework.response import Response

from atalaya.application.emergencias.monitoreo import DatosEventoPrueba
from atalaya.application.emergencias.suscripciones import DatosSuscriptor
from atalaya.domain.emergencias.nodos import DatosNodo, EstadoNodo, Rango
from atalaya.domain.emergencias.riesgo import EventoRiesgo
from atalaya.domain.emergencias.suscripcion import Suscriptor
from atalaya.infrastructure.composition.emergencias import contenedor_emergencias as emergencias
from atalaya.interfaces.http.shared.vistas import VistaApi, cuenta_actual, validar


class Limite(serializers.Serializer):
    limite = serializers.IntegerField(min_value=1, max_value=100, required=False, default=30)


class Serie(serializers.Serializer):
    rango = serializers.ChoiceField(choices=[r.value for r in Rango], required=False, default="1h")


class NuevoSuscriptor(serializers.Serializer):
    telefono = serializers.CharField(max_length=30)
    zona = serializers.CharField(max_length=80)
    rol = serializers.ChoiceField(choices=["ciudadano", "autoridad"], default="ciudadano")
    nombre = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")


MAX_CSV_BYTES = 1024 * 1024


class ArchivoSuscriptores(serializers.Serializer):
    archivo = serializers.FileField()
    zona = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")

    def validate_archivo(self, archivo: Any) -> Any:
        if not archivo.name.lower().endswith((".csv", ".txt")):
            raise serializers.ValidationError("El archivo debe ser .csv.")
        if archivo.size > MAX_CSV_BYTES:
            raise serializers.ValidationError("El archivo supera 1 MB.")
        return archivo


def _texto_csv(archivo: Any) -> str:
    contenido = archivo.read()
    try:
        return str(contenido.decode("utf-8-sig"))
    except UnicodeDecodeError:
        # Excel en Windows guarda en latin-1.
        return str(contenido.decode("latin-1"))


class Nodo(serializers.Serializer):
    zona = serializers.CharField(max_length=80)
    nombre = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    punto_seguro = serializers.CharField(
        max_length=160, required=False, allow_blank=True, default=""
    )
    ruta = serializers.CharField(max_length=160, required=False, allow_blank=True, default="")
    lat = serializers.FloatField(required=False, allow_null=True, default=None)
    lon = serializers.FloatField(required=False, allow_null=True, default=None)


class EventoPrueba(serializers.Serializer):
    nodo_id = serializers.CharField(max_length=64)
    nivel = serializers.IntegerField(min_value=0, max_value=2)
    tipo = serializers.ChoiceField(choices=["deslizamiento", "inundacion"], default="deslizamiento")
    motivo = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


def _fecha(valor: Any) -> str | None:
    return valor.isoformat() if valor else None


def _evento(e: EventoRiesgo) -> dict[str, Any]:
    return {
        "id": e.id,
        "creado": e.creado.isoformat(),
        "nodo_id": e.nodo_id,
        "zona": e.zona,
        "nivel": int(e.nivel),
        "nivel_anterior": None if e.nivel_anterior is None else int(e.nivel_anterior),
        "tipo": e.tipo.value,
        "motivo": e.motivo,
        "fuente": e.fuente,
        "probabilidad": e.probabilidad,
    }


def _nodo(n: EstadoNodo) -> dict[str, Any]:
    return {
        "nodo_id": n.nodo_id,
        "nombre": n.nombre,
        "zona": n.zona,
        "tipo": n.tipo,
        "lat": n.lat,
        "lon": n.lon,
        "punto_seguro": n.punto_seguro,
        "ruta": n.ruta,
        "nivel": int(n.nivel),
    }


def _suscriptor(s: Suscriptor) -> dict[str, Any]:
    return {
        "id": s.id,
        "telefono": s.telefono,
        "zona": s.zona,
        "rol": s.rol.value,
        "nombre": s.nombre,
        "activo": s.activo,
    }


class VistaStaff(VistaApi):
    permission_classes = [IsAdminUser]


class ConfiguracionVista(VistaApi):
    """Para el panel: si Supabase esta listo, las zonas y el numero del QR."""

    def get(self, request: Request) -> Response:
        cuenta_actual(request)
        zonas = emergencias.listar_zonas().ejecutar()
        return Response(
            {
                "supabase": emergencias.configurado,
                "zonas": zonas,
                "numero_whatsapp": emergencias.numero_de_inscripcion().ejecutar(),
            }
        )


class NodosVista(VistaApi):
    def get(self, request: Request) -> Response:
        cuenta_actual(request)
        return Response(
            {
                "nodos": [
                    {
                        "nodo_id": v.estado.nodo_id,
                        "nombre": v.estado.nombre,
                        "zona": v.estado.zona,
                        "tipo": v.estado.tipo,
                        "lat": v.estado.lat,
                        "lon": v.estado.lon,
                        "punto_seguro": v.estado.punto_seguro,
                        "ruta": v.estado.ruta,
                        "nivel": int(v.estado.nivel),
                        "ultima_lectura": _fecha(v.estado.ultima_lectura),
                        "en_linea": v.en_linea,
                    }
                    for v in emergencias.consultar_nodos().ejecutar()
                ]
            }
        )


class LecturasVista(VistaApi):
    def get(self, request: Request, nodo_id: str) -> Response:
        cuenta_actual(request)
        rango = Rango.desde(validar(Serie, request.query_params)["rango"])
        serie = emergencias.consultar_lecturas().ejecutar(nodo_id, rango)
        return Response(
            {
                "nodo_id": serie.nodo_id,
                "rango": serie.rango.value,
                "cubeta_segundos": serie.cubeta_segundos,
                "puntos": [
                    {
                        "t": p.instante.isoformat(),
                        "rot_x": p.rot_x,
                        "rot_y": p.rot_y,
                        "delta_incl": p.delta_incl,
                        "suelo": p.suelo,
                        "gota": p.gota,
                        "temperatura": p.temperatura,
                        "humedad_aire": p.humedad_aire,
                        "muestras": p.muestras,
                    }
                    for p in serie.puntos
                ],
            }
        )


class EventosVista(VistaApi):
    def get(self, request: Request) -> Response:
        cuenta_actual(request)
        limite = validar(Limite, request.query_params)["limite"]
        return Response(
            {"eventos": [_evento(e) for e in emergencias.listar_eventos().ejecutar(limite)]}
        )


class AlertasVista(VistaApi):
    def get(self, request: Request) -> Response:
        cuenta_actual(request)
        limite = validar(Limite, request.query_params)["limite"]
        return Response(
            {
                "alertas": [
                    {
                        "evento_id": r.evento_id,
                        "zona": r.zona,
                        "plantilla": r.plantilla,
                        "total": r.total,
                        "en_cola": r.en_cola,
                        "enviados": r.enviados,
                        "entregados": r.entregados,
                        "fallidos": r.fallidos,
                        "ultima": _fecha(r.ultima),
                    }
                    for r in emergencias.resumir_alertas().ejecutar(limite)
                ]
            }
        )


class NodosRegistradosVista(VistaStaff):
    """Nodos de la red, aunque Supabase no este configurado."""

    def get(self, request: Request) -> Response:
        cuenta_actual(request)
        return Response({"nodos": [_nodo(n) for n in emergencias.gestionar_nodos().listar()]})


class NodoVista(VistaStaff):
    def put(self, request: Request, nodo_id: str) -> Response:
        cuenta_actual(request)
        d = validar(Nodo, request.data)
        nodo = emergencias.gestionar_nodos().actualizar(
            nodo_id,
            DatosNodo(d["zona"], d["nombre"], d["punto_seguro"], d["ruta"], d["lat"], d["lon"]),
        )
        return Response(_nodo(nodo))


class SuscriptoresVista(VistaStaff):
    def get(self, request: Request) -> Response:
        cuenta_actual(request)
        lista = emergencias.gestionar_suscriptores().listar()
        return Response({"suscriptores": [_suscriptor(s) for s in lista]})

    def post(self, request: Request) -> Response:
        cuenta_actual(request)
        datos = validar(NuevoSuscriptor, request.data)
        creado = emergencias.gestionar_suscriptores().crear(
            DatosSuscriptor(datos["telefono"], datos["zona"], datos["rol"], datos["nombre"] or None)
        )
        return Response(_suscriptor(creado), status=201)


class ImportarSuscriptoresVista(VistaStaff):
    """CSV con telefono, zona, nombre y rol; la zona del formulario cubre las filas sin zona."""

    parser_classes = [MultiPartParser]

    def post(self, request: Request) -> Response:
        cuenta_actual(request)
        datos = validar(ArchivoSuscriptores, request.data)
        resultado = emergencias.importar_suscriptores().ejecutar(
            _texto_csv(datos["archivo"]), datos["zona"] or None
        )
        return Response(
            {
                "nuevos": resultado.nuevos,
                "actualizados": resultado.actualizados,
                "total_errores": resultado.total_errores,
                "errores": [{"linea": e.linea, "motivo": e.motivo} for e in resultado.errores],
            }
        )


class SuscriptorVista(VistaStaff):
    def delete(self, request: Request, suscriptor_id: int) -> Response:
        cuenta_actual(request)
        emergencias.gestionar_suscriptores().eliminar(suscriptor_id)
        return Response(status=204)


class EventoPruebaVista(VistaStaff):
    """Inserta un evento con fuente 'prueba': el trabajador lo avisa como uno real."""

    def post(self, request: Request) -> Response:
        cuenta_actual(request)
        datos = validar(EventoPrueba, request.data)
        evento_id = emergencias.crear_evento_prueba().ejecutar(
            DatosEventoPrueba(
                datos["nodo_id"],
                datos["nivel"],
                datos["tipo"],
                datos["motivo"] or "evento de prueba",
            )
        )
        return Response({"id": evento_id}, status=201)


class ReintentarVista(VistaStaff):
    def post(self, request: Request, evento_id: int) -> Response:
        cuenta_actual(request)
        aceptados = emergencias.reintentar_alertas().ejecutar(evento_id)
        return Response({"reenviados": aceptados})
