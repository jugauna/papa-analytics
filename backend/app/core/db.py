from sqlalchemy import create_engine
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


def init_db() -> None:
    from app import models  # noqa: F401

    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.projects_dir.mkdir(parents=True, exist_ok=True)
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    _migrate_odm_job_times()
    _migrate_project_flight()
    _migrate_zone_role()
    _migrate_layer_stats()
    _migrate_session_last_seen()
    _migrate_cultivo()
    _bootstrap_admin()


def _migrate_cultivo() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        projects = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='projects'")
        if projects.first() is not None:
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(projects)")}
            additions = {
                "field_id": "VARCHAR(36) DEFAULT ''",
                "buffer_m": "FLOAT DEFAULT 0",
                "canopy_pct": "FLOAT",
                "canopy_kind": "VARCHAR(16) DEFAULT ''",
                "desiccation_json": "TEXT DEFAULT ''",
                "index_json": "TEXT DEFAULT ''",
                "dose_product": "VARCHAR(80) DEFAULT ''",
                "dose_unit": "VARCHAR(8) DEFAULT 'kg'",
                "dose_price": "FLOAT",
            }
            for name, decl in additions.items():
                if name not in cols:
                    conn.exec_driver_sql(f"ALTER TABLE projects ADD COLUMN {name} {decl}")
        zones = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='zones'")
        if zones.first() is not None:
            cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(zones)")}
            if "dose" not in cols:
                conn.exec_driver_sql("ALTER TABLE zones ADD COLUMN dose FLOAT")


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


def _migrate_odm_job_times() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        existing = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='odm_jobs'")
        if existing.first() is None:
            return
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(odm_jobs)")}
        if "started_at" not in cols:
            conn.exec_driver_sql("ALTER TABLE odm_jobs ADD COLUMN started_at DATETIME")
            conn.exec_driver_sql("UPDATE odm_jobs SET started_at = created_at WHERE started_at IS NULL")
        if "sensor" not in cols:
            conn.exec_driver_sql("ALTER TABLE odm_jobs ADD COLUMN sensor VARCHAR(8) DEFAULT 'rgb'")
            conn.exec_driver_sql("UPDATE odm_jobs SET sensor = 'rgb' WHERE sensor IS NULL OR sensor = ''")
        if "finished_at" not in cols:
            conn.exec_driver_sql("ALTER TABLE odm_jobs ADD COLUMN finished_at DATETIME")
            conn.exec_driver_sql(
                "UPDATE odm_jobs SET finished_at = updated_at "
                "WHERE finished_at IS NULL AND status IN ('completed', 'failed', 'canceled')"
            )


def _migrate_project_flight() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        existing = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='projects'")
        if existing.first() is None:
            return
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(projects)")}
        additions = {
            "flight_started_at": "DATETIME",
            "flight_ended_at": "DATETIME",
            "flight_lat": "FLOAT",
            "flight_lon": "FLOAT",
            "weather_json": "TEXT",
            "weather_sky": "VARCHAR(40)",
        }
        for name, decl in additions.items():
            if name not in cols:
                conn.exec_driver_sql(f"ALTER TABLE projects ADD COLUMN {name} {decl}")


def _migrate_zone_role() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        existing = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='zones'")
        if existing.first() is None:
            return
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(zones)")}
        if "role" not in cols:
            conn.exec_driver_sql("ALTER TABLE zones ADD COLUMN role VARCHAR(24) DEFAULT 'annotation'")
            conn.exec_driver_sql("UPDATE zones SET role = 'annotation' WHERE role IS NULL OR role = ''")
        if "class_key" not in cols:
            conn.exec_driver_sql("ALTER TABLE zones ADD COLUMN class_key VARCHAR(32) DEFAULT ''")


def _migrate_layer_stats() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        existing = conn.exec_driver_sql("SELECT name FROM sqlite_master WHERE type='table' AND name='layers'")
        if existing.first() is None:
            return
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(layers)")}
        if "gsd_cm" not in cols:
            conn.exec_driver_sql("ALTER TABLE layers ADD COLUMN gsd_cm FLOAT")
        if "file_bytes" not in cols:
            conn.exec_driver_sql("ALTER TABLE layers ADD COLUMN file_bytes INTEGER DEFAULT 0")


def _migrate_session_last_seen() -> None:
    if not settings.database_url.startswith("sqlite"):
        return
    with engine.begin() as conn:
        existing = conn.exec_driver_sql(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='auth_sessions'"
        )
        if existing.first() is None:
            return
        cols = {row[1] for row in conn.exec_driver_sql("PRAGMA table_info(auth_sessions)")}
        if "last_seen" not in cols:
            conn.exec_driver_sql("ALTER TABLE auth_sessions ADD COLUMN last_seen DATETIME")
            conn.exec_driver_sql(
                "UPDATE auth_sessions SET last_seen = CURRENT_TIMESTAMP WHERE last_seen IS NULL"
            )
