"""TC-02: /files sirve los rasters de los proyectos y nada más."""

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.services.auth import file_access_token


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "backup_keep", 0)
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def _get(client, path):
    return client.get(f"{path}?token={file_access_token(path)}")


def test_el_raster_del_proyecto_se_sirve(client):
    folder = settings.projects_dir / "p-prueba"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "vari_cog.tif").write_bytes(b"tif")
    response = _get(client, "/files/projects/p-prueba/vari_cog.tif")
    assert response.status_code == 200
    assert response.content == b"tif"


@pytest.mark.parametrize("path", ["/files/papa.db", "/files/reports/x.pdf", "/files/incoming/vuelo/DJI_0001.JPG"])
def test_la_base_y_lo_demas_no_se_sirven(client, path):
    # Aun con un token válido para esa ruta, fuera de projects/ no hay nada publicado.
    assert _get(client, path).status_code == 404


def test_sin_token_ni_sesion_no_entra(client):
    assert client.get("/files/projects/p-prueba/vari_cog.tif").status_code == 401
