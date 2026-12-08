"""Sin backend/.env.supabase el modulo responde 'no configurado' y nunca simula datos."""

from typing import Any, NoReturn

from atalaya.domain.shared.errores import ServicioNoDisponible

MENSAJE = "Supabase no está configurado: crea backend/.env.supabase y vuelve a levantar."


class SupabaseNoConfigurado:
    """Cumple todos los repositorios y consultas del modulo: cualquier uso avisa."""

    def __getattr__(self, nombre: str) -> Any:
        def no_configurado(*_args: Any, **_kwargs: Any) -> NoReturn:
            raise ServicioNoDisponible(MENSAJE)

        return no_configurado
