"""TC-08: nombres de vuelo y archivos del depósito."""

import io

import pytest

from app.services import deposito as deposito_service
from app.services.deposito import (
    create_flight,
    flight_sort_key,
    safe_filename,
    save_flight_file,
    slugify,
)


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


@pytest.fixture
def deposito(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    create_flight("2026-10-02-prueba")
    return tmp_path / "incoming" / "2026-10-02-prueba"


def test_la_foto_se_copia_desde_el_archivo_subido(deposito):
    saved = save_flight_file("2026-10-02-prueba", "DJI_0001.JPG", io.BytesIO(b"x" * 3000))
    assert saved == {"name": "DJI_0001.JPG", "bytes": 3000, "skipped": False}
    assert [p.name for p in deposito.iterdir()] == ["DJI_0001.JPG"]


def test_la_misma_foto_no_se_vuelve_a_escribir(deposito):
    save_flight_file("2026-10-02-prueba", "DJI_0001.JPG", io.BytesIO(b"x" * 10))
    again = save_flight_file("2026-10-02-prueba", "DJI_0001.JPG", io.BytesIO(b"y" * 10))
    assert again["skipped"] is True
    assert (deposito / "DJI_0001.JPG").read_bytes() == b"x" * 10


def test_la_foto_grande_se_rechaza_sin_dejar_archivo(deposito, monkeypatch):
    monkeypatch.setattr(deposito_service, "MAX_FILE_BYTES", 100)
    with pytest.raises(ValueError):
        save_flight_file("2026-10-02-prueba", "DJI_0001.JPG", io.BytesIO(b"x" * 101))
    assert list(deposito.iterdir()) == []
