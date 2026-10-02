"""Copia diaria de la base.

Los rasters se rearman desde el disco compartido; la base no. En el Ubuntu `/backups`
es `/mnt/vuelos/backups`. Queda fuera de `/data` porque `/files` publica esa carpeta.
"""

from __future__ import annotations

import logging
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy.engine import make_url

from app.core.config import settings

log = logging.getLogger("backup")
PREFIX = "papa-"
CHECK_SECONDS = 3600


def database_path() -> Path | None:
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite" or not url.database:
        return None
    return Path(url.database)


def backups(folder: Path) -> list[Path]:
    """Copias de la más vieja a la más nueva. El nombre lleva la fecha y ordena solo."""
    if not folder.is_dir():
        return []
    return sorted(folder.glob(f"{PREFIX}*.db"))


def backup_database(source: Path, folder: Path, keep: int) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    dest = folder / f"{PREFIX}{stamp}.db"
    partial = folder / f".{dest.name}.part"
    partial.unlink(missing_ok=True)
    # La API de backup de SQLite copia una foto consistente aunque la app esté escribiendo.
    # Un cp del archivo en ese momento puede dejar una base rota.
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        out = sqlite3.connect(partial)
        try:
            src.backup(out)
            check = out.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            out.close()
    finally:
        src.close()
    if check != "ok":
        partial.unlink(missing_ok=True)
        raise RuntimeError(f"La copia no pasó el chequeo: {check}")
    partial.replace(dest)
    for old in backups(folder)[: -max(1, keep)]:
        old.unlink(missing_ok=True)
    return dest


def backup_due(folder: Path, every_hours: float, now: float | None = None) -> bool:
    existing = backups(folder)
    if not existing:
        return True
    now = time.time() if now is None else now
    return now - existing[-1].stat().st_mtime >= every_hours * 3600


def _loop(source: Path) -> None:
    while True:
        try:
            if backup_due(settings.backup_dir, settings.backup_every_hours):
                dest = backup_database(source, settings.backup_dir, settings.backup_keep)
                log.info("Copia de la base en %s", dest)
        except Exception:
            log.exception("No se pudo copiar la base a %s", settings.backup_dir)
        time.sleep(CHECK_SECONDS)


def start_backups() -> None:
    source = database_path()
    if source is None or settings.backup_keep <= 0:
        return
    threading.Thread(target=_loop, args=(source,), daemon=True, name="papa-backup").start()
