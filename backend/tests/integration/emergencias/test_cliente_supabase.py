"""La URL de Supabase se acepta tal como la copia la persona."""

import pytest

from atalaya.infrastructure.adapters.supabase.cliente import url_rest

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
