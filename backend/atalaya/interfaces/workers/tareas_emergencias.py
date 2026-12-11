"""Microservicio de alertas: python -m atalaya.interfaces.workers.tareas_emergencias

Cada pocos segundos hace dos pasos:
1. Motor de riesgo: lee las lecturas nuevas de Supabase (lecturas_sensores, con el
   diagnostico de la IA del nodo) y registra un evento cuando cambia el nivel.
2. Alertas: avisa por WhatsApp a la zona de cada evento nuevo.
Sin Supabase solo hace el paso 2 (eventos de prueba del staff). Una sola replica.
"""

import logging
import os
import threading

logger = logging.getLogger(__name__)
INTERVALO = float(os.environ.get("EMERGENCIAS_INTERVALO_SEGUNDOS") or 2)


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.base")
    import django

    django.setup()
    from atalaya.domain.shared.errores import ErrorDominio
    from atalaya.infrastructure.composition.emergencias import contenedor_emergencias

    detenido = threading.Event()
    if not contenedor_emergencias.configurado:
        logger.warning("Supabase no está configurado: el motor de riesgo no corre.")
    motor = contenedor_emergencias.detectar_cambios()
    procesar = contenedor_emergencias.procesar_eventos()
    logger.info("Trabajador de alertas de emergencia iniciado.")
    while not detenido.is_set():
        if contenedor_emergencias.configurado:
            try:
                motor.ejecutar()
            except ErrorDominio as error:
                logger.warning(
                    "No se pudo leer lecturas_sensores (%s); se reintenta.", error.codigo
                )
            except Exception:
                logger.exception("Fallo inesperado en el motor de riesgo; se reintenta.")
        try:
            for resultado in procesar.ejecutar():
                logger.info("Evento %s: %s", resultado.evento_id, resultado.motivo)
        except ErrorDominio as error:
            logger.warning("No se pudo procesar los eventos (%s); se reintenta.", error.codigo)
        except Exception:
            logger.exception("Fallo inesperado al procesar eventos; se reintenta.")
        detenido.wait(INTERVALO)


if __name__ == "__main__":
    main()
