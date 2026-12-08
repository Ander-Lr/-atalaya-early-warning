"""Microservicio de alertas: python -m atalaya.interfaces.workers.tareas_emergencias

Escucha eventos_riesgo en Supabase y avisa por WhatsApp a la zona. Lee con un
cursor cada pocos segundos en lugar de Realtime: la conexion sale desde aqui
(no hace falta URL publica), sobrevive a cortes de red sin perder eventos y al
arrancar revisa los recientes. Debe correr una sola replica.
"""

import logging
import os
import threading

logger = logging.getLogger(__name__)
INTERVALO = float(os.environ.get("EMERGENCIAS_INTERVALO_SEGUNDOS") or 2)
ESPERA_SIN_CONFIGURAR = 30.0


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.base")
    import django

    django.setup()
    from atalaya.domain.shared.errores import ErrorDominio
    from atalaya.infrastructure.composition.emergencias import contenedor_emergencias

    detenido = threading.Event()
    while not contenedor_emergencias.configurado and not detenido.is_set():
        logger.warning("Supabase no está configurado; el trabajador de alertas espera.")
        detenido.wait(ESPERA_SIN_CONFIGURAR)
    procesar = contenedor_emergencias.procesar_eventos()
    logger.info("Trabajador de alertas de emergencia iniciado.")
    while not detenido.is_set():
        try:
            for resultado in procesar.ejecutar():
                logger.info("Evento %s: %s", resultado.evento_id, resultado.motivo)
        except ErrorDominio as error:
            logger.warning("No se pudo leer eventos_riesgo (%s); se reintenta.", error.codigo)
        except Exception:
            logger.exception("Fallo inesperado al procesar eventos; se reintenta.")
        detenido.wait(INTERVALO)


if __name__ == "__main__":
    main()
