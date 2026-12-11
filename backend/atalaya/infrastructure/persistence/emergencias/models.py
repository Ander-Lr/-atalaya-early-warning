"""Tablas propias del modulo de emergencias. Las lecturas siguen en Supabase."""

from django.db import models


class NodoMonitoreado(models.Model):
    """Donde esta cada sensor: sale en las alertas y en el dashboard."""

    nodo_id = models.CharField("nodo", max_length=64, primary_key=True)
    nombre = models.CharField(max_length=80, blank=True)
    zona = models.CharField(max_length=80, blank=True, db_index=True)
    lat = models.FloatField("latitud", null=True, blank=True)
    lon = models.FloatField("longitud", null=True, blank=True)
    tipo = models.CharField(max_length=40, blank=True)
    punto_seguro = models.CharField(max_length=160, blank=True)
    ruta = models.CharField("ruta de evacuación", max_length=160, blank=True)
    creado = models.DateTimeField()

    class Meta:
        db_table = "emergencias_nodo"
        ordering = ["nodo_id"]
        verbose_name = "nodo"
        verbose_name_plural = "nodos"

    def __str__(self) -> str:
        return f"{self.nodo_id} · {self.zona or 'sin zona'}"


class EventoRiesgoModelo(models.Model):
    creado = models.DateTimeField(db_index=True)
    nodo_id = models.CharField(max_length=64)
    zona = models.CharField(max_length=80, null=True, blank=True)
    nivel = models.PositiveSmallIntegerField()
    nivel_anterior = models.PositiveSmallIntegerField(null=True, blank=True)
    tipo = models.CharField(max_length=20)
    motivo = models.CharField(max_length=200, blank=True)
    fuente = models.CharField(max_length=10)
    probabilidad = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = "emergencias_evento"
        indexes = [models.Index(fields=["nodo_id", "-id"], name="evento_nodo_id")]


class SuscriptorModelo(models.Model):
    telefono = models.CharField(max_length=15, unique=True)
    zona = models.CharField(max_length=80, db_index=True)
    rol = models.CharField(max_length=10)
    nombre = models.CharField(max_length=80, blank=True)
    activo = models.BooleanField(default=True)
    creado = models.DateTimeField()

    class Meta:
        db_table = "emergencias_suscriptor"
        verbose_name = "suscriptor"
        verbose_name_plural = "suscriptores"


class AlertaEnviadaModelo(models.Model):
    evento = models.ForeignKey(EventoRiesgoModelo, on_delete=models.CASCADE, related_name="alertas")
    suscriptor = models.ForeignKey(
        SuscriptorModelo, on_delete=models.CASCADE, related_name="alertas"
    )
    plantilla = models.CharField(max_length=20)
    zona = models.CharField(max_length=80)
    estado = models.CharField(max_length=10, db_index=True)
    envio_id = models.UUIDField(unique=True)
    id_externo = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    error = models.CharField(max_length=500, blank=True)
    enviado_at = models.DateTimeField()
    actualizado_at = models.DateTimeField()

    class Meta:
        db_table = "emergencias_alerta"
        constraints = [
            models.UniqueConstraint(
                fields=["evento", "suscriptor"], name="alerta_evento_suscriptor"
            )
        ]
        indexes = [
            models.Index(fields=["zona", "plantilla", "-enviado_at"], name="alerta_zona_plantilla")
        ]
