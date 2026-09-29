"""TC-08: nombres de vuelo y archivos del depósito."""

import pytest

from app.services.deposito import flight_sort_key, safe_filename, slugify


def test_el_nombre_del_vuelo_cambia_espacios_por_guiones():
    assert slugify("2026-09-28 Lote Norte") == "2026-09-28-Lote-Norte"


@pytest.mark.parametrize("value", ["", " ", "a", "../secreto", "lote/norte"])
def test_nombre_de_vuelo_rechazado(value):
    with pytest.raises(ValueError):
        slugify(value)


def test_acepta_jpeg_y_rechaza_zip():
    assert safe_filename("DJI_0001.JPG") == "DJI_0001.JPG"
    with pytest.raises(ValueError):
        safe_filename("vuelo.zip")
    with pytest.raises(ValueError):
        safe_filename("../etc/passwd")


def test_los_vuelos_se_ordenan_por_fecha_del_nombre():
    rows = [
        {"name": "2026-09-01-a"},
        {"name": "sin-fecha"},
        {"name": "2026-09-28-b"},
    ]
    ordered = sorted(rows, key=flight_sort_key)
    assert [row["name"] for row in ordered] == [
        "sin-fecha",
        "2026-09-01-a",
        "2026-09-28-b",
    ]
