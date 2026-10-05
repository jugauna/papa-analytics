"""Versión de la app (sin caso de uso): la barra de sesión muestra versión y commit del armado."""

from app.version import __version__


def test_la_version_viene_con_el_commit_del_armado(client, monkeypatch):
    monkeypatch.setenv("GIT_COMMIT", "eac5f0b")
    monkeypatch.setenv("BUILD_DATE", "2026-10-04T22:00Z")
    assert client.get("/api/version").json() == {
        "version": __version__,
        "commit": "eac5f0b",
        "built": "2026-10-04T22:00Z",
    }
    assert client.get("/health").json()["version"] == __version__


def test_sin_commit_queda_vacio(client, monkeypatch):
    monkeypatch.delenv("GIT_COMMIT", raising=False)
    monkeypatch.delenv("BUILD_DATE", raising=False)
    assert client.get("/api/version").json()["commit"] == ""
