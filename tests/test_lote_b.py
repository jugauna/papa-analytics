"""TC-02, TC-06 y TC-07: tareas en la base, errores para la persona y permisos del informe."""

import time

import pytest

from app.core.db import SessionLocal
from app.core.errors import Conflict, NotFound, UserError
from app.models import Project, Task
from app.services import background


def _wait(project_id: str, task_id: str) -> dict:
    for _ in range(100):
        state = background.get_task(project_id, task_id)
        if state["status"] != "running":
            return state
        time.sleep(0.02)
    raise AssertionError("la tarea no terminó")


def test_la_tarea_guarda_su_resultado_en_la_base(client):
    task = background.start_task("p-ok", lambda: {"zonas": 3})
    assert _wait("p-ok", task.id) == {"id": task.id, "status": "completed", "message": "", "result": {"zonas": 3}}


def test_el_error_para_la_persona_queda_como_motivo(client):
    def falla():
        raise UserError("Generá VARI primero")

    task = background.start_task("p-falla", falla)
    state = _wait("p-falla", task.id)
    assert state["status"] == "failed" and state["message"] == "Generá VARI primero"


def test_un_calculo_por_proyecto(client):
    gate = {"open": False}

    def lento():
        while not gate["open"]:
            time.sleep(0.01)

    first = background.start_task("p-lento", lento)
    with pytest.raises(Conflict):
        background.start_task("p-lento", lambda: None)
    gate["open"] = True
    _wait("p-lento", first.id)


def test_lo_que_corria_al_reiniciar_queda_fallido(client):
    db = SessionLocal()
    db.add(Task(id="cortada", project_id="p-reinicio", status="running"))
    db.commit()
    db.close()
    assert background.fail_interrupted_tasks() >= 1
    state = background.get_task("p-reinicio", "cortada")
    assert state["status"] == "failed" and "reinició" in state["message"]


def test_tarea_de_otro_proyecto_no_se_ve(client):
    task = background.start_task("p-uno", lambda: 1)
    _wait("p-uno", task.id)
    with pytest.raises(NotFound):
        background.get_task("p-otro", task.id)


def test_el_error_del_servicio_llega_como_400(login):
    client = login("editor")
    pid = client.post("/api/projects", json={"name": "Sin capas"}).json()["id"]
    response = client.post(f"/api/projects/{pid}/indices", json={"indices": ["vari"]})
    assert response.status_code == 400
    assert response.json() == {"detail": "Importá un ortomosaico RGB primero"}
    assert client.get("/api/projects/no-existe/cultivo").status_code == 404


def test_el_visor_baja_el_informe_sin_cambiar_las_notas(login):
    editor = login("editor")
    pid = editor.post("/api/projects", json={"name": "Lote", "notes": "del editor"}).json()["id"]
    visor = login("visor")
    start = visor.post(f"/api/projects/{pid}/reports/pdf", json={"notes": "del visor", "weather_sky": "Lluvia"})
    assert start.status_code == 200
    assert _wait(pid, start.json()["id"])["status"] == "completed"
    db = SessionLocal()
    project = db.get(Project, pid)
    assert project.notes == "del editor" and project.weather_sky != "Lluvia"
    db.close()


def test_el_visor_no_edita(login):
    editor = login("editor")
    pid = editor.post("/api/projects", json={"name": "Lote"}).json()["id"]
    visor = login("visor")
    assert visor.patch(f"/api/projects/{pid}", json={"notes": "x"}).status_code == 403
    assert visor.post(f"/api/projects/{pid}/series").status_code == 403


def test_el_informe_se_arma_aparte_y_se_baja_una_vez(login):
    client = login("editor")
    pid = client.post("/api/projects", json={"name": 'Lote "Sur"'}).json()["id"]
    start = client.post(f"/api/projects/{pid}/reports/pdf", json={"notes": ""})
    assert start.status_code == 200 and set(start.json()) == {"id", "status"}
    state = _wait(pid, start.json()["id"])
    assert state["status"] == "completed", state
    url = f"/api/projects/{pid}/reports/{state['result']['file']}?filename={state['result']['filename']}"
    first = client.get(url)
    assert first.status_code == 200 and first.content[:4] == b"%PDF"
    assert 'filename="Lote_Sur.pdf"' in first.headers["content-disposition"]
    assert client.get(url).status_code == 404


def test_no_se_baja_un_informe_de_otro_proyecto(login):
    client = login("editor")
    assert client.get("/api/projects/otro/reports/..%2Fpapa.db").status_code == 404
    assert client.get("/api/projects/otro/reports/x.pdf").status_code == 404


def test_abrir_el_proyecto_no_vuelve_a_buscar_el_vuelo_enseguida(login, monkeypatch):
    from app.services import flight

    calls = []
    monkeypatch.setattr(flight, "apply_flight_meta", lambda db, pid, folder=None: calls.append(pid))
    client = login("editor")
    pid = client.post("/api/projects", json={"name": "Sin fotos"}).json()["id"]
    for _ in range(3):
        assert client.get(f"/api/projects/{pid}").status_code == 200
    assert calls == [pid]


def test_la_fecha_del_vuelo_se_carga_a_mano(login):
    client = login("editor")
    pid = client.post("/api/projects", json={"name": "GeoTIFF importado"}).json()["id"]
    out = client.patch(f"/api/projects/{pid}", json={"flight_started_at": "2026-09-01T09:30:00-03:00"}).json()
    assert out["flight_started_at"].startswith("2026-09-01T12:30:00")
    db = SessionLocal()
    project = db.get(Project, pid)
    assert project.weather_json == "" and project.context_checked_at is None
    db.close()
    cleared = client.patch(f"/api/projects/{pid}", json={"flight_started_at": None}).json()
    assert cleared["flight_started_at"] is None
    # Un cambio de otra cosa no toca la fecha.
    client.patch(f"/api/projects/{pid}", json={"flight_started_at": "2026-09-20T12:00:00Z"})
    assert client.patch(f"/api/projects/{pid}", json={"notes": "x"}).json()["flight_started_at"].startswith("2026-09-20")


def test_el_proyecto_devuelve_el_nombre_del_lote(login):
    """ProjectOut.field_name se completa con el lote guardado (antes salía siempre vacío)."""
    editor = login("editor")
    pid = editor.post("/api/projects", json={"name": "Con lote"}).json()["id"]
    assert editor.get(f"/api/projects/{pid}").json()["field_name"] == ""
    respuesta = editor.patch(f"/api/projects/{pid}", json={"field_name": "Lote Norte"})
    assert respuesta.status_code == 200 and respuesta.json()["field_name"] == "Lote Norte"
    assert editor.get(f"/api/projects/{pid}").json()["field_name"] == "Lote Norte"
    assert any(p["field_name"] == "Lote Norte" for p in editor.get("/api/projects").json())
