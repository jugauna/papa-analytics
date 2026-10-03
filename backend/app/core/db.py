from pathlib import Path

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


class Base(DeclarativeBase):
    pass


connect_args = {}
if settings.database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


MIGRATIONS = Path(__file__).resolve().parent.parent / "migrations"
BASELINE = "0001"


def _alembic_config():
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(MIGRATIONS))
    return cfg


def init_db() -> None:
    from alembic import command

    from app import models  # noqa: F401

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    tables = set(inspect(engine).get_table_names())
    cfg = _alembic_config()
    if "alembic_version" not in tables and "projects" in tables:
        # Base de antes de Alembic: se completa a mano hasta 0001 y se marca.
        from app.core.legacy_migrations import upgrade_to_baseline

        upgrade_to_baseline()
        command.stamp(cfg, BASELINE)
    command.upgrade(cfg, "head")
    _bootstrap_admin()


def _bootstrap_admin() -> None:
    from app.services.auth import bootstrap_admin

    db = SessionLocal()
    try:
        user = bootstrap_admin(db)
        if user:
            print(f"Administrador inicial creado: {user.username}", flush=True)
        if settings.auth_secret == "dev-change-me":
            print("AUTH_SECRET usa el valor de desarrollo. Cambialo en .env para internet.", flush=True)
    finally:
        db.close()
