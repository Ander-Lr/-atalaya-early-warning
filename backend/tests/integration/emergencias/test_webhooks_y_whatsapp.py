"""Webhooks firmados del gateway y conexion del numero de WhatsApp contra PostgreSQL."""

import json
import time
from typing import Any
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client
from rest_framework_simplejwt.tokens import AccessToken

from atalaya.infrastructure.adapters.mensajeria import whatsapp
from atalaya.infrastructure.composition.emergencias import contenedor_emergencias
from atalaya.infrastructure.composition.root import contenedor
from atalaya.infrastructure.persistence.identidad.models import CuentaIdentidad
from atalaya.interfaces.http.webhooks.firma import FirmaInvalida, firmar, verificar

pytestmark = pytest.mark.django_db
Usuario = get_user_model()
SECRETO = "secreto-de-prueba"
WEBHOOKS = "/api/v1/webhooks/whatsapp/"
COMANDO = "atalaya.application.emergencias.suscripciones.AtenderComando.ejecutar"


@pytest.fixture(autouse=True)
def entorno(settings: Any) -> None:
    settings.WHATSAPP_WEBHOOK_TOKEN = SECRETO
    settings.CANAL_MENSAJERIA = "fake"
    settings.SUPABASE_URL = ""
    cache.clear()


def aviso(
    ruta: str, datos: dict[str, Any], secreto: str = SECRETO, desfase: int = 0, **extra: str
) -> Any:
    cuerpo = json.dumps(datos).encode()
    tiempo = str(int(time.time()) + desfase)
    cabeceras = {
        "HTTP_X_ATALAYA_TIEMPO": tiempo,
        "HTTP_X_ATALAYA_FIRMA": firmar(cuerpo, tiempo, secreto),
        **extra,
    }
    return Client().post(WEBHOOKS + ruta, cuerpo, content_type="application/json", **cabeceras)


def sesion(nombre: str, staff: bool = False) -> Client:
    usuario = Usuario.objects.create_user(f"{nombre}@prueba.local", is_staff=staff)
    public_id = contenedor.generador_ids().nuevo()
    CuentaIdentidad.objects.create(usuario=usuario, public_id=public_id)
    token = AccessToken.for_user(usuario)
    token["public_id"] = str(public_id)
    return Client(HTTP_AUTHORIZATION=f"Bearer {token}")


def test_la_firma_coincide_con_la_del_gateway() -> None:
    """Mismo calculo que index.js: HMAC-SHA256 de "<tiempo>.<cuerpo>"."""
    cuerpo = '{"id": "wa.1", "texto": "Bája ✓"}'.encode()
    firma = firmar(cuerpo, "1762190000", "secreto")
    assert firma.startswith("sha256=") and len(firma) == 71
    verificar(cuerpo, "1762190000", firma, "secreto", 1762190000)
    with pytest.raises(FirmaInvalida):
        verificar(cuerpo + b" ", "1762190000", firma, "secreto", 1762190000)
    with pytest.raises(FirmaInvalida):
        verificar(cuerpo, "ayer", firma, "secreto", 1762190000)


@pytest.mark.parametrize(
    "manipular",
    [
        lambda: Client().post(WEBHOOKS + "mensajes", {}, content_type="application/json"),
        lambda: aviso("mensajes", {"telefono": "593991112222", "texto": "hola"}, "otro"),
        lambda: aviso("mensajes", {"telefono": "593991112222", "texto": "hola"}, desfase=-400),
        lambda: aviso("acuses", {"id_externo": "x", "estado": "leido"}, desfase=400),
        lambda: aviso(
            "resultados",
            {"telefono": "1", "estado": "enviado"},
            HTTP_X_ATALAYA_FIRMA="sha256=" + "0" * 64,
        ),
    ],
)
def test_un_aviso_sin_firma_valida_responde_401(manipular: Any) -> None:
    respuesta = manipular()
    assert respuesta.status_code == 401
    assert respuesta["Content-Type"] == "application/problem+json"


def test_sin_secreto_configurado_se_rechaza_todo(settings: Any) -> None:
    settings.WHATSAPP_WEBHOOK_TOKEN = ""
    assert aviso("mensajes", {"telefono": "593991112222", "texto": "hola"}, "").status_code == 401


def test_un_aviso_mal_formado_responde_422() -> None:
    assert aviso("mensajes", {"telefono": "593991112222"}).status_code == 422
    assert aviso("acuses", {"id_externo": "x", "estado": "visto"}).status_code == 422
    datos = {"telefono": "1", "estado": "enviado", "envio_id": "abc"}
    assert aviso("resultados", datos).status_code == 422


def test_un_mensaje_repetido_no_se_atiende_dos_veces(settings: Any) -> None:
    settings.SUPABASE_URL = "https://proyecto.supabase.co"
    settings.SUPABASE_SERVICE_KEY = "sb_secret_prueba"
    datos = {"id": "wa.entrante.1", "telefono": "593991112222", "texto": "ALTA Valle Hermoso"}
    with patch(COMANDO, return_value=object()) as comando:
        primero = aviso("mensajes", datos)
        segundo = aviso("mensajes", datos)
    assert primero.json() == {"repetido": False, "comando": True}
    assert segundo.json() == {"repetido": True, "comando": False}
    comando.assert_called_once_with("593991112222", "ALTA Valle Hermoso")


def test_sin_supabase_las_suscripciones_igual_se_atienden() -> None:
    # Los suscriptores viven en la base de Atalaya: ALTA y BAJA no necesitan Supabase.
    with patch(COMANDO, return_value=True) as comando:
        respuesta = aviso("mensajes", {"id": "wa.2", "telefono": "593991112222", "texto": "BAJA"})
    assert respuesta.json() == {"repetido": False, "comando": True}
    comando.assert_called_once()
    assert aviso("acuses", {"id_externo": "x", "estado": "leido"}).json() == {"actualizados": 0}
    resultado = {"telefono": "1", "estado": "fallido", "envio_id": None}
    assert aviso("resultados", resultado).json() == {"actualizados": 0}


def test_las_rutas_de_whatsapp_son_solo_para_staff() -> None:
    ana = sesion("ana")
    for metodo, ruta in [("get", "estado"), ("post", "vinculacion"), ("post", "cerrar-sesion")]:
        url = f"/api/v1/whatsapp/{ruta}"
        assert getattr(ana, metodo)(url).status_code == 403
        assert getattr(Client(), metodo)(url).status_code == 401


def test_whatsapp_con_el_canal_falso() -> None:
    admin = sesion("staff", staff=True)
    assert admin.get("/api/v1/whatsapp/estado").json() == {
        "conectado": True,
        "codigo_vinculacion": None,
        "qr": None,
    }
    respuesta = admin.post(
        "/api/v1/whatsapp/vinculacion", {"telefono": "0991112222"}, content_type="application/json"
    )
    assert respuesta.status_code == 409


class Gateway:
    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.llamadas: list[tuple[str, str, Any]] = []
        self.respuestas: dict[str, tuple[int, Any]] = {}
        monkeypatch.setattr(whatsapp.requests, "request", self.request)

    def request(self, metodo: str, url: str, timeout: int = 0, **datos: Any) -> Any:
        ruta = url.split("3001", 1)[1]
        self.llamadas.append((metodo, ruta, datos.get("json")))
        if ruta not in self.respuestas:
            raise whatsapp.requests.ConnectionError()
        estado, cuerpo = self.respuestas[ruta]
        respuesta = whatsapp.requests.Response()
        respuesta.status_code = estado
        respuesta._content = json.dumps(cuerpo).encode()
        return respuesta


def test_whatsapp_contra_el_gateway(monkeypatch: pytest.MonkeyPatch, settings: Any) -> None:
    settings.CANAL_MENSAJERIA = "whatsapp"
    settings.WHATSAPP_API_URL = "http://gateway:3001"
    gateway = Gateway(monkeypatch)
    admin = sesion("staff", staff=True)
    gateway.respuestas["/api/qr"] = (200, {"ready": False, "qr": "2@abc,def", "pairing_code": None})
    assert admin.get("/api/v1/whatsapp/estado").json() == {
        "conectado": False,
        "codigo_vinculacion": None,
        "qr": "2@abc,def",
    }
    con_codigo = {"ready": False, "qr": "2@viejo", "pairing_code": "XY12-ZW34"}
    gateway.respuestas["/api/qr"] = (200, con_codigo)
    assert admin.get("/api/v1/whatsapp/estado").json()["codigo_vinculacion"] == "XY12-ZW34"
    gateway.respuestas["/api/request-pairing"] = (200, {"success": True, "code": "AB12-CD34"})
    respuesta = admin.post(
        "/api/v1/whatsapp/vinculacion",
        {"telefono": "099 111 2222"},
        content_type="application/json",
    )
    assert respuesta.json()["codigo"] == "AB12-CD34"
    assert gateway.llamadas[-1] == ("POST", "/api/request-pairing", {"phone": "593991112222"})
    gateway.respuestas["/api/request-pairing"] = (400, {"error": "Ya hay un numero conectado."})
    respuesta = admin.post(
        "/api/v1/whatsapp/vinculacion", {"telefono": "0991112222"}, content_type="application/json"
    )
    assert respuesta.status_code == 409
    gateway.respuestas["/api/logout"] = (200, {"success": True})
    assert admin.post("/api/v1/whatsapp/cerrar-sesion").status_code == 200
    del gateway.respuestas["/api/qr"]
    assert admin.get("/api/v1/whatsapp/estado").status_code == 503


def test_el_staff_asigna_la_zona_de_un_nodo_sin_supabase() -> None:
    contenedor_emergencias.nodos().asegurar("Node1")
    admin, ana = sesion("staff", staff=True), sesion("ana")
    url = "/api/v1/emergencias/nodos/Node1"
    datos = {"zona": " Valle Hermoso ", "punto_seguro": "la escuela", "ruta": "la vía"}
    assert ana.put(url, datos, content_type="application/json").status_code == 403
    respuesta = admin.put(url, datos, content_type="application/json")
    assert respuesta.status_code == 200
    assert respuesta.json()["zona"] == "Valle Hermoso"
    assert admin.get("/api/v1/emergencias/nodos").json()["nodos"][0]["punto_seguro"] == "la escuela"
    assert admin.put(url, {"zona": ""}, content_type="application/json").status_code == 422
    otro = admin.put("/api/v1/emergencias/nodos/Nadie", datos, content_type="application/json")
    assert otro.status_code == 404
    assert admin.get("/api/v1/monitoreo/nodos").status_code == 503
    assert admin.get("/api/v1/monitoreo/configuracion").json()["zonas"] == ["Valle Hermoso"]


def test_el_staff_importa_suscriptores_desde_un_csv() -> None:
    contenedor_emergencias.nodos().asegurar("Node1")
    admin, ana = sesion("staff", staff=True), sesion("ana")
    admin.put(
        "/api/v1/emergencias/nodos/Node1", {"zona": "Aloag"}, content_type="application/json"
    )
    url = "/api/v1/emergencias/suscriptores/importar"
    contenido = "telefono;zona;nombre;rol\n0991112222;;Ana;autoridad\n0991113333;Quito;Luis;\n"
    archivo = SimpleUploadedFile("contactos.csv", contenido.encode("latin-1"), "text/csv")
    assert ana.post(url, {"archivo": archivo}).status_code == 403
    archivo.seek(0)
    respuesta = admin.post(url, {"archivo": archivo, "zona": "Aloag"})
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert (datos["nuevos"], datos["actualizados"], datos["total_errores"]) == (1, 0, 1)
    assert datos["errores"][0]["linea"] == 3
    lista = admin.get("/api/v1/emergencias/suscriptores").json()["suscriptores"]
    assert [(s["telefono"], s["zona"], s["rol"]) for s in lista] == [
        ("593991112222", "Aloag", "autoridad")
    ]
    imagen = SimpleUploadedFile("foto.png", b"x", "image/png")
    assert admin.post(url, {"archivo": imagen}).status_code == 422
