from django.urls import path

from atalaya.interfaces.http.emergencias import vistas as v

urlpatterns = [
    path("monitoreo/configuracion", v.ConfiguracionVista.as_view()),
    path("monitoreo/nodos", v.NodosVista.as_view()),
    path("monitoreo/nodos/<str:nodo_id>/lecturas", v.LecturasVista.as_view()),
    path("monitoreo/eventos", v.EventosVista.as_view()),
    path("monitoreo/alertas", v.AlertasVista.as_view()),
    path("emergencias/nodos", v.NodosRegistradosVista.as_view()),
    path("emergencias/nodos/<str:nodo_id>", v.NodoVista.as_view()),
    path("emergencias/suscriptores", v.SuscriptoresVista.as_view()),
    path("emergencias/suscriptores/importar", v.ImportarSuscriptoresVista.as_view()),
    path("emergencias/suscriptores/<int:suscriptor_id>", v.SuscriptorVista.as_view()),
    path("emergencias/eventos-prueba", v.EventoPruebaVista.as_view()),
    path("emergencias/eventos/<int:evento_id>/reintentar", v.ReintentarVista.as_view()),
]
