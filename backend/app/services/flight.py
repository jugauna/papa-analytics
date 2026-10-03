from __future__ import annotations

import json
import logging
import math
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image
from PIL.ExifTags import GPSTAGS, IFD

from app.core.config import settings
from app.models import PhotogrammetryJob, Project
from app.services.odm import list_images
from app.services.weather import fetch_weather

log = logging.getLogger("flight")

ART = timezone(timedelta(hours=-3))
DJI_FILE = re.compile(r"DJI_(\d{14})", re.IGNORECASE)
DJI_FOLDER = re.compile(r"DJI_(\d{12})", re.IGNORECASE)
ISO_DT = re.compile(r"(20\d{2}[-/]\d{2}[-/]\d{2})[ T](\d{2}:\d{2}:\d{2})")
COORD = re.compile(r"(-?\d{1,3}\.\d+)\s*[, ]\s*(-?\d{1,3}\.\d+)")


def _parse_dji_stamp(stamp: str) -> datetime | None:
    try:
        if len(stamp) >= 14:
            dt = datetime.strptime(stamp[:14], "%Y%m%d%H%M%S")
        elif len(stamp) >= 12:
            dt = datetime.strptime(stamp[:12], "%Y%m%d%H%M")
        else:
            return None
        return dt.replace(tzinfo=ART)
    except ValueError:
        return None


def _parse_exif_dt(path: Path) -> datetime | None:
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            ifd = exif.get_ifd(IFD.Exif) if exif else {}
            raw = ifd.get(36867) or ifd.get(36868) or (exif.get(306) if exif else None)
    except Exception:
        return None
    if not raw:
        return None
    text = str(raw).replace("-", ":")
    try:
        dt = datetime.strptime(text[:19], "%Y:%m:%d %H:%M:%S")
        return dt.replace(tzinfo=ART)
    except ValueError:
        return None


def _ratio(value) -> float:
    if hasattr(value, "numerator"):
        return float(value.numerator) / float(value.denominator or 1)
    if isinstance(value, tuple) and len(value) == 2:
        return float(value[0]) / float(value[1] or 1)
    return float(value)


def _dms(values, ref: str) -> float | None:
    if not values or len(values) < 3:
        return None
    deg = _ratio(values[0]) + _ratio(values[1]) / 60 + _ratio(values[2]) / 3600
    if str(ref).upper() in {"S", "W"}:
        deg = -deg
    return deg


def _parse_exif_gps(path: Path) -> tuple[float, float] | None:
    try:
        with Image.open(path) as img:
            exif = img.getexif()
            gps = exif.get_ifd(IFD.GPSInfo) if exif else {}
    except Exception:
        return None
    if not gps:
        return None
    named = {GPSTAGS.get(key, key): value for key, value in gps.items()}
    lat = _dms(named.get("GPSLatitude"), named.get("GPSLatitudeRef") or "N")
    lon = _dms(named.get("GPSLongitude"), named.get("GPSLongitudeRef") or "E")
    if lat is None or lon is None:
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    return lat, lon


def _times_from_names(paths: list[Path]) -> list[datetime]:
    found: list[datetime] = []
    for path in paths:
        match = DJI_FILE.search(path.name)
        if match:
            dt = _parse_dji_stamp(match.group(1))
            if dt:
                found.append(dt)
    if not found:
        for path in paths[:1] + paths[-1:]:
            dt = _parse_exif_dt(path)
            if dt:
                found.append(dt)
    return found


def _gps_from_sample(paths: list[Path]) -> tuple[float, float] | None:
    if not paths:
        return None
    picks = [paths[0], paths[len(paths) // 2], paths[-1]]
    for path in picks:
        gps = _parse_exif_gps(path)
        if gps:
            return gps
    return None


def _parse_sidecar(folder: Path) -> tuple[list[datetime], tuple[float, float] | None]:
    times: list[datetime] = []
    gps = None
    for path in folder.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".mrk", ".obs", ".txt", ".nav"}:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for match in ISO_DT.finditer(text):
            raw = f"{match.group(1).replace('/', '-')} {match.group(2)}"
            try:
                times.append(datetime.strptime(raw, "%Y-%m-%d %H:%M:%S").replace(tzinfo=ART))
            except ValueError:
                continue
        if gps is None:
            for match in COORD.finditer(text):
                a, b = float(match.group(1)), float(match.group(2))
                lat, lon = (a, b) if abs(a) <= 90 else (b, a)
                if -90 <= lat <= 90 and -180 <= lon <= 180 and abs(lat) > 1 and abs(lon) > 1:
                    gps = (lat, lon)
                    break
        if times and gps:
            break
    return times, gps


def extract_from_folder(folder: Path | None) -> dict:
    meta = {
        "started_at": None,
        "ended_at": None,
        "lat": None,
        "lon": None,
        "image_count": 0,
    }
    if not folder or not Path(folder).exists():
        return meta
    root = Path(folder)
    images = list_images(root)
    meta["image_count"] = len(images)
    times = _times_from_names(images)
    if not times:
        folder_match = DJI_FOLDER.search(root.name) or DJI_FOLDER.search(str(root))
        if folder_match:
            dt = _parse_dji_stamp(folder_match.group(1))
            if dt:
                times = [dt]
    side_times, side_gps = _parse_sidecar(root)
    times.extend(side_times)
    gps = _gps_from_sample(images) or side_gps
    if times:
        times.sort()
        meta["started_at"] = times[0]
        meta["ended_at"] = times[-1]
    if gps:
        meta["lat"], meta["lon"] = gps
    return meta


def discover_image_folder(db, project: Project) -> Path | None:
    flight = settings.projects_dir / project.id / "flight"
    if flight.exists() and list_images(flight):
        return flight
    jobs = (
        db.query(PhotogrammetryJob)
        .filter(PhotogrammetryJob.project_id == project.id)
        .order_by(PhotogrammetryJob.created_at.desc())
        .all()
    )
    for job in jobs:
        if job.images_dir:
            path = Path(job.images_dir)
            if path.exists() and list_images(path):
                return path
    # Sin fotos propias no hay fecha: tomar la carpeta más grande del Depósito le daba a un
    # GeoTIFF importado la fecha y el clima de otro vuelo.
    return None


def center_from_project(project: Project) -> tuple[float | None, float | None]:
    if project.flight_lat is not None and project.flight_lon is not None:
        return project.flight_lat, project.flight_lon
    for layer in project.layers:
        if layer.west or layer.east or layer.south or layer.north:
            return (layer.south + layer.north) / 2, (layer.west + layer.east) / 2
    return None, None


def apply_flight_meta(db, project_id: str, folder: Path | None = None) -> Project | None:
    project = db.get(Project, project_id)
    if not project:
        return None
    source = Path(folder) if folder else discover_image_folder(db, project)
    extracted = extract_from_folder(source)
    if extracted["started_at"] and not project.flight_started_at:
        start = extracted["started_at"]
        end = extracted["ended_at"]
        project.flight_started_at = start.astimezone(timezone.utc) if start.tzinfo else start
        project.flight_ended_at = end.astimezone(timezone.utc) if end and end.tzinfo else end
    if extracted["lat"] is not None and project.flight_lat is None:
        project.flight_lat = extracted["lat"]
        project.flight_lon = extracted["lon"]
    if project.flight_lat is None:
        lat, lon = center_from_project(project)
        if lat is not None:
            project.flight_lat = lat
            project.flight_lon = lon
    db.add(project)
    db.flush()
    return project


CONTEXT_RETRY = timedelta(minutes=10)


def ensure_project_context(db, project: Project) -> Project:
    """Completa fecha, centro y clima del vuelo. Sin datos, vuelve a buscar recién a los 10 minutos."""
    needs_flight = project.flight_started_at is None or project.flight_lat is None
    needs_weather = bool(project.flight_started_at and project.flight_lat is not None and not project.weather_json)
    if not needs_flight and not needs_weather:
        return project
    now = datetime.now(timezone.utc)
    checked = as_utc(project.context_checked_at)
    if checked and now - checked < CONTEXT_RETRY:
        return project
    project.context_checked_at = now
    if needs_flight:
        try:
            apply_flight_meta(db, project.id)
        except Exception as exc:
            log.warning("No se pudieron extraer metadatos de vuelo: %s", exc)
        if project.flight_lat is None:
            lat, lon = center_from_project(project)
            if lat is not None:
                project.flight_lat = lat
                project.flight_lon = lon
    if project.flight_started_at and project.flight_lat is not None and not project.weather_json:
        weather = fetch_weather(project.flight_lat, project.flight_lon, project.flight_started_at)
        project.weather_json = json.dumps(weather, ensure_ascii=False) if weather else "{}"
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def set_flight_date(project: Project, when: datetime | None) -> None:
    """Fecha cargada a mano. Cambia el día, así que el clima se vuelve a buscar."""
    project.flight_started_at = as_utc(when)
    project.flight_ended_at = as_utc(when)
    project.weather_json = ""
    project.context_checked_at = None


def weather_dict(project: Project) -> dict | None:
    if not project.weather_json:
        return None
    try:
        data = json.loads(project.weather_json)
    except json.JSONDecodeError:
        return None
    if not data:
        return None
    if project.weather_sky:
        data["label"] = project.weather_sky
    return data


def duration_seconds(project: Project) -> float:
    start = project.flight_started_at
    end = project.flight_ended_at or start
    if not start or not end:
        return 0.0
    return max(0.0, (as_utc(end) - as_utc(start)).total_seconds())


def format_duration(seconds: float) -> str:
    total = int(round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def format_art(value: datetime | None) -> str:
    value = as_utc(value)
    if value is None:
        return "—"
    local = value.astimezone(ART)
    return local.strftime("%d/%m/%Y %H:%M") + " ART"


def layer_center(layer) -> tuple[float, float]:
    return ((layer.south + layer.north) / 2, (layer.west + layer.east) / 2)


def layer_area_ha(layer) -> float:
    west, south, east, north = layer.west, layer.south, layer.east, layer.north
    ring = [(west, south), (east, south), (east, north), (west, north), (west, south)]
    r = 6378137.0
    area = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i]
        x2, y2 = ring[i + 1]
        area += math.radians(x2 - x1) * (2 + math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
    return abs(area * r * r / 2) / 10_000.0


def gsd_cm(path: str | Path | None) -> float | None:
    if not path or not Path(path).exists():
        return None
    import rasterio

    with rasterio.open(path) as src:
        px = abs(src.transform.a)
        if src.crs and getattr(src.crs, "is_geographic", False):
            lat = (src.bounds.bottom + src.bounds.top) / 2
            meters = px * 111_320 * math.cos(math.radians(lat))
        else:
            meters = px
    return meters * 100
