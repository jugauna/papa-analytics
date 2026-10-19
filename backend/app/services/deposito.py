from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from shutil import copyfileobj, rmtree
from typing import BinaryIO

from app.core.config import settings
from app.services.odm import IMAGE_EXTS, count_by_sensor
from app.core.errors import UserError

FLIGHT_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{1,79}$")
DATE_PREFIX_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
ALLOWED_EXTS = IMAGE_EXTS | {".mrk", ".txt", ".json", ".csv"}
MAX_FILE_BYTES = 90 * 1024 * 1024
CHUNK_BYTES = 1024 * 1024


def flights_root() -> Path:
    settings.incoming_dir.mkdir(parents=True, exist_ok=True)
    return settings.incoming_dir.resolve()


def mosaicos_root() -> Path:
    path = settings.data_dir / "mosaicos"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def slugify(name: str) -> str:
    text = (name or "").strip().replace(" ", "-")
    if not FLIGHT_RE.match(text):
        raise UserError("Nombre: 2–80 caracteres (letras, números, . _ -), sin espacios")
    return text


def resolve_flight(name: str) -> Path:
    root = flights_root()
    target = (root / slugify(name)).resolve()
    if root not in target.parents and target != root:
        raise UserError("La carpeta tiene que estar dentro del Depósito")
    return target


def safe_filename(name: str) -> str:
    filename = Path(name or "archivo").name
    if filename in {"", ".", ".."} or "/" in filename or "\\" in filename:
        raise UserError("Nombre de archivo inválido")
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED_EXTS:
        raise UserError(f"Tipo no permitido: {suffix or 'sin extensión'}")
    return filename


def collect_files(path: Path) -> list[Path]:
    return [p for p in path.rglob("*") if p.is_file()]


def scan_files(path: Path) -> list[tuple[str, int, float]]:
    """(nombre, bytes, mtime) de cada archivo de la carpeta y sus subcarpetas, en un solo recorrido.
    En Windows la entrada del directorio ya trae el tamaño y la fecha: con Path.rglob + stat eran tres
    llamadas por archivo, y 8.400 fotos de un vuelo con dos cámaras tardaban 0,43 s en cada clic del
    Depósito de la desktop (0,017 s así)."""
    found: list[tuple[str, int, float]] = []
    pending = [str(path)]
    while pending:
        try:
            with os.scandir(pending.pop()) as entries:
                for entry in entries:
                    try:
                        if entry.is_dir(follow_symlinks=False):
                            pending.append(entry.path)
                        elif entry.is_file():
                            stat = entry.stat()
                            found.append((entry.name, stat.st_size, stat.st_mtime))
                    except OSError:
                        continue  # un archivo que desapareció a mitad del recorrido
        except OSError:
            continue
    return found


def flight_summary(path: Path) -> dict:
    files = scan_files(path)
    images = [Path(name) for name, _size, _mtime in files if Path(name).suffix.lower() in IMAGE_EXTS]
    bytes_total = sum(size for _name, size, _mtime in files)
    mtimes = [mtime for _name, _size, mtime in files] or [path.stat().st_mtime]
    mosaic = mosaicos_root() / path.name
    mosaic_files = [p for p in mosaic.iterdir() if p.is_file()] if mosaic.is_dir() else []
    counts = count_by_sensor(images)
    return {
        "name": path.name,
        "files": len(files),
        "images": len(images),
        "rgb": counts["rgb"],
        "ms": counts["ms"],
        "bytes": bytes_total,
        "updated_at": datetime.fromtimestamp(max(mtimes), tz=timezone.utc),
        "mosaicos": len(mosaic_files),
    }


def flight_sort_key(row: dict) -> tuple[str, str]:
    match = DATE_PREFIX_RE.match(row["name"])
    date = match.group(1) if match else ""
    return (date, row["name"])


def list_flights() -> list[dict]:
    rows = [flight_summary(path) for path in flights_root().iterdir() if path.is_dir()]
    dated = [row for row in rows if DATE_PREFIX_RE.match(row["name"])]
    other = [row for row in rows if not DATE_PREFIX_RE.match(row["name"])]
    return sorted(dated, key=flight_sort_key, reverse=True) + sorted(other, key=lambda row: row["name"])


def create_flight(name: str) -> dict:
    path = resolve_flight(name)
    path.mkdir(parents=True, exist_ok=True)
    return flight_summary(path)


def list_flight_files(name: str) -> dict:
    path = resolve_flight(name)
    if not path.is_dir():
        raise FileNotFoundError(f"No existe el vuelo {name}")
    files = []
    with os.scandir(path) as entries:
        for entry in sorted(entries, key=lambda e: (e.name.lower(), e.name)):
            try:
                if not entry.is_file():
                    continue
                stat = entry.stat()
            except OSError:
                continue
            files.append(
                {
                    "name": entry.name,
                    "bytes": stat.st_size,
                    "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc),
                }
            )
    return {"flight": flight_summary(path), "files": files}


def save_flight_file(name: str, filename: str, source: BinaryIO, overwrite: bool = False) -> dict:
    """Copia la foto por partes. Nunca entera en memoria."""
    source.seek(0, os.SEEK_END)
    size = source.tell()
    source.seek(0)
    if size > MAX_FILE_BYTES:
        raise UserError("El archivo supera 90 MB. Subilo suelto, no en ZIP.")
    path = resolve_flight(name)
    if not path.is_dir():
        raise FileNotFoundError(f"No existe el vuelo {name}")
    dest = path / safe_filename(filename)
    if dest.exists() and dest.stat().st_size == size and not overwrite:
        return {"name": dest.name, "bytes": dest.stat().st_size, "skipped": True}
    # Se escribe aparte y se renombra: un corte a mitad no deja una foto trunca con el nombre final.
    partial = path / f".{dest.name}.part"
    try:
        with partial.open("wb") as out:
            copyfileobj(source, out, CHUNK_BYTES)
        os.replace(partial, dest)
    finally:
        partial.unlink(missing_ok=True)
    return {"name": dest.name, "bytes": dest.stat().st_size, "skipped": False}


def delete_flight(name: str) -> dict:
    root = flights_root()
    path = resolve_flight(name)
    if path == root:
        raise UserError("No se puede borrar la raíz del Depósito")
    if not path.is_dir():
        raise FileNotFoundError(f"No existe el vuelo {name}")
    summary = flight_summary(path)
    rmtree(path)
    return {
        "ok": True,
        "name": summary["name"],
        "files": summary["files"],
        "bytes": summary["bytes"],
        "mosaicos": summary["mosaicos"],
    }
