"""TC-01 y TC-02: reglas de usuario y contraseña."""

import pytest

from app.services.auth import (
    ROLES,
    hash_password,
    validate_password,
    validate_username,
    verify_password,
)


def test_usuario_valido_se_normaliza():
    assert validate_username("  Admin.01 ") == "admin.01"


@pytest.mark.parametrize("value", ["ab", "con espacio", "ñandú", "a" * 41])
def test_usuario_invalido(value):
    with pytest.raises(ValueError):
        validate_username(value)


def test_clave_corta():
    with pytest.raises(ValueError):
        validate_password("1234567")


def test_clave_de_ocho_y_roles():
    assert validate_password("12345678") == "12345678"
    assert ROLES == ("admin", "editor", "visor")


def test_la_clave_hasheada_verifica():
    hashed = hash_password("12345678")
    assert verify_password("12345678", hashed)
    assert not verify_password("otra-clave", hashed)
