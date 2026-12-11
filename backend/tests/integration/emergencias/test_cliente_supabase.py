"""La URL de Supabase se acepta tal como la copia la persona."""

import pytest

from atalaya.infrastructure.adapters.supabase.cliente import _mensaje, url_rest

BASE = "https://proyecto.supabase.co/rest/v1"


@pytest.mark.parametrize(
    "url",
    [
        "https://proyecto.supabase.co",
        "https://proyecto.supabase.co/",
        "https://proyecto.supabase.co/rest/v1",
        "https://proyecto.supabase.co/rest/v1/",
        "  https://proyecto.supabase.co/rest/v1/  ",
    ],
)
def test_la_ruta_rest_no_se_duplica(url: str) -> None:
    assert url_rest(url) == BASE


def test_si_falta_la_tabla_de_lecturas_se_explica() -> None:
    texto = _mensaje(404, "Could not find the table 'public.lecturas_sensores' in the schema cache")
    assert "lecturas_sensores" in texto and "SUPABASE_URL" in texto


def test_una_clave_rechazada_se_explica() -> None:
    assert "SUPABASE_SERVICE_KEY" in _mensaje(401, "Invalid API key")
