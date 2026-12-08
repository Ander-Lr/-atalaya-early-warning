"""Comprueba que la integración corre sobre PostgreSQL con las migraciones."""

import pytest
from django.db import connection


@pytest.mark.django_db
def test_usa_postgresql() -> None:
    assert connection.vendor == "postgresql"


@pytest.mark.django_db
def test_tablas_de_identidad_existen() -> None:
    tablas = set(connection.introspection.table_names())
    assert {"identidad_cuenta", "identidad_desafio", "auth_user"} <= tablas
    # Campanas, contactos y creditos ya no forman parte de Atalaya.
    assert not {"contacts", "campaigns", "messages"} & tablas
