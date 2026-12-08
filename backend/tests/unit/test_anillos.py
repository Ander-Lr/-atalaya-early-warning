"""Comprueba que los anillos y módulos de la arquitectura existen."""

import importlib

import pytest

MODULOS = ["shared", "identidad", "ia", "emergencias"]
PAQUETES = [
    "atalaya.infrastructure.adapters",
    "atalaya.infrastructure.persistence",
    "atalaya.infrastructure.composition",
    "atalaya.interfaces.http.shared",
    "atalaya.interfaces.workers",
    *[f"atalaya.domain.{modulo}" for modulo in MODULOS],
    *[f"atalaya.application.{modulo}" for modulo in MODULOS],
]


@pytest.mark.parametrize("paquete", PAQUETES)
def test_paquete_existe(paquete: str) -> None:
    assert importlib.import_module(paquete)
