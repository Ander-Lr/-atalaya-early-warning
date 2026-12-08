"""Rutas de Atalaya: la API v1 y el panel de administración."""

from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Atalaya — Panel de control"
admin.site.site_title = "Atalaya"
admin.site.index_title = "Administración"

urlpatterns = [
    path("api/v1/", include("atalaya.interfaces.http.urls")),
    path("admin/", admin.site.urls),
]
