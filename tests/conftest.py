import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


@pytest.fixture
def client(monkeypatch):
    """La app entera, con la base de DATABASE_URL migrada por Alembic al arrancar."""
    from fastapi.testclient import TestClient

    from app.core.config import settings

    monkeypatch.setattr(settings, "backup_keep", 0)
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def login(client):
    """Entra con un usuario nuevo del rol pedido y devuelve el cliente con la cookie."""

    def _login(role: str):
        from app.core.db import SessionLocal
        from app.services.auth import create_user

        username = f"{role}-{uuid.uuid4().hex[:6]}"
        db = SessionLocal()
        try:
            create_user(db, username, "clave-de-prueba", role)
            db.commit()
        finally:
            db.close()
        response = client.post("/api/auth/login", json={"username": username, "password": "clave-de-prueba"})
        assert response.status_code == 200, response.text
        return client

    return _login
