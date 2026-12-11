"""Microservicio node-monitor: python -m atalaya.interfaces.workers.monitor_nodos

Cada pocos segundos revisa la ultima lectura de cada nodo. Si un nodo lleva
mas de NODO_SIN_SENAL_SEGUNDOS sin enviar, registra un evento nodo_offline;
el trabajador de alertas lo avisa solo a las autoridades. Necesita Supabase.
"""

import logging
import os
import threading

logger = logging.getLogger(__name__)
INTERVALO = float(os.environ.get("MONITOR_INTERVALO_SEGUNDOS") or 15)
ESPERA_SIN_CONFIGURAR = 30.0


def main() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.base")
    import django

    django.setup()
    from atalaya.domain.shared.errores import ErrorDominio
    from atalaya.infrastructure.composition.emergencias import contenedor_emergencias

    detenido = threading.Event()
    while not contenedor_emergencias.configurado and not detenido.is_set():
        logger.warning("Supabase no está configurado; el monitor de nodos espera.")
        detenido.wait(ESPERA_SIN_CONFIGURAR)
    logger.info("Monitor de nodos iniciado.")
    while not detenido.is_set():
        try:
            for nodo_id in contenedor_emergencias.detectar_nodos_sin_senal().ejecutar():
                logger.warning("Nodo %s sin señal: se registró nodo_offline.", nodo_id)
        except ErrorDominio as error:
            logger.warning("No se pudo revisar los nodos (%s); se reintenta.", error.codigo)
        except Exception:
            logger.exception("Fallo inesperado en el monitor de nodos; se reintenta.")
        detenido.wait(INTERVALO)


if __name__ == "__main__":
    main()
