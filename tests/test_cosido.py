"""TC-09: el cosido con el motor de la Yoga (Surco o NodeODM), con un motor falso en la LAN."""

import httpx
import pytest

from app.core.config import settings
from app.services import odm as odm_service

YOGA = "http://192.168.0.50:3001"


@pytest.fixture
def motor(monkeypatch):
    """Cambia la respuesta de /info del motor: un dict, o None para un motor apagado."""
    monkeypatch.setattr(settings, "nodeodm_url", YOGA)
    estado = {"info": None}

    def handler(request: httpx.Request) -> httpx.Response:
        if estado["info"] is None:
            raise httpx.ConnectError("sin respuesta", request=request)
        return httpx.Response(200, json=estado["info"])

    monkeypatch.setattr(
        odm_service,
        "_client",
        lambda timeout=120.0: httpx.Client(base_url=YOGA, transport=httpx.MockTransport(handler)),
    )
    return estado


def test_con_la_yoga_apagada_no_se_crea_el_trabajo(login, motor):
    client = login("editor")
    pid = client.post("/api/projects", json={"name": "Vuelo sin motor"}).json()["id"]

    status = client.get("/api/odm/status").json()
    assert status["available"] is False
    assert status["remote"] is True
    assert status["engine"] == ""

    response = client.post(
        f"/api/odm/jobs/{pid}",
        data={"preset": "rapido", "sensor": "rgb"},
        files={"files": ("DJI_0001_D.JPG", b"no es una foto", "image/jpeg")},
    )
    assert response.status_code == 503
    assert "Cosido para la web" in response.json()["detail"]
    assert client.get(f"/api/odm/jobs/{pid}").json() == []


@pytest.mark.parametrize(("info", "engine"), [({"engine": "surco"}, "surco"), ({"engine": "odm"}, "odm")])
def test_el_estado_dice_que_motor_atiende(login, motor, info, engine):
    client = login("editor")
    motor["info"] = {"version": "2.5.0", **info}

    status = client.get("/api/odm/status").json()
    assert status["available"] is True
    assert status["engine"] == engine
    assert status["label"] == "Yoga"
