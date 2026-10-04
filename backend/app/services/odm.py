from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.core.errors import UserError

IMAGE_EXTS = {".jpg", ".jpeg", ".tif", ".tiff", ".png"}
# DJI Mavic 3M: RGB = *_D.JPG, bandas = *_MS_G|R|RE|NIR.TIF. No se pueden coser juntas.
MS_BAND_RE = re.compile(r"_MS_(G|R|RE|NIR)\.tiff?$", re.IGNORECASE)
SENSORS = ("rgb", "ms")
SENSOR_LABELS = {"rgb": "RGB", "ms": "multiespectrales"}
ODM_STATUSES = {
    10: "queued",
    20: "running",
    30: "failed",
    40: "completed",
    50: "canceled",
}

# NodeODM espera values como string ("true"), no booleanos JSON.
PRESETS: dict[str, list[dict]] = {
    "rapido": [
        {"name": "fast-orthophoto", "value": True},
        {"name": "resize-to", "value": 2048},
        {"name": "feature-quality", "value": "medium"},
        {"name": "pc-quality", "value": "low"},
        {"name": "orthophoto-resolution", "value": 5},
        {"name": "max-concurrency", "value": 4},
        {"name": "matcher-neighbors", "value": 24},
        {"name": "skip-3dmodel", "value": True},
        {"name": "skip-report", "value": True},
        {"name": "optimize-disk-space", "value": True},
    ],
    "notebook": [
        {"name": "fast-orthophoto", "value": True},
        {"name": "dsm", "value": True},
        {"name": "feature-quality", "value": "medium"},
        {"name": "pc-quality", "value": "low"},
        {"name": "orthophoto-resolution", "value": 5},
        {"name": "max-concurrency", "value": 4},
        {"name": "matcher-neighbors", "value": 24},
        {"name": "skip-3dmodel", "value": True},
        {"name": "skip-report", "value": True},
        {"name": "optimize-disk-space", "value": True},
    ],
    "calidad": [
        {"name": "dsm", "value": True},
        {"name": "feature-quality", "value": "high"},
        {"name": "pc-quality", "value": "medium"},
        {"name": "orthophoto-resolution", "value": 2},
        {"name": "max-concurrency", "value": 6},
        {"name": "matcher-neighbors", "value": 24},
    ],
}

# Bandas de la Mavic 3M sin achicar: el resize rompe los TIFF de 16 bits y la metadata de irradiancia.
MS_OPTIONS: list[dict] = [
    {"name": "fast-orthophoto", "value": True},
    {"name": "radiometric-calibration", "value": "camera+sun"},
    {"name": "feature-quality", "value": "medium"},
    {"name": "pc-quality", "value": "low"},
    {"name": "orthophoto-resolution", "value": 10},
    {"name": "auto-boundary", "value": True},
    {"name": "max-concurrency", "value": 4},
    {"name": "matcher-neighbors", "value": 24},
    {"name": "skip-3dmodel", "value": True},
    {"name": "skip-report", "value": True},
    {"name": "optimize-disk-space", "value": True},
]


def job_options(preset: str, sensor: str) -> list[dict]:
    if sensor == "ms":
        return MS_OPTIONS
    return PRESETS.get(preset, PRESETS["notebook"])


def _client(timeout: float = 120.0) -> httpx.Client:
    return httpx.Client(base_url=settings.nodeodm_url.rstrip("/"), timeout=timeout)


def odm_is_remote() -> bool:
    host = (urlparse(settings.nodeodm_url).hostname or "").lower()
    return host not in {"nodeodm", "localhost", "127.0.0.1"}


def odm_label() -> str:
    return "Yoga" if odm_is_remote() else "NodeODM"


def odm_engine() -> str:
    """El motor que contesta en NODEODM_URL: "odm" (NodeODM) o "surco" (Surco de Papa Field, en
    la Yoga, con la misma API). Vacío si no contesta."""
    try:
        with _client(timeout=3.0) as client:
            return str(client.get("/info").json().get("engine") or "")
    except Exception:
        return ""


def odm_available() -> tuple[bool, str]:
    name = odm_label()
    try:
        with _client(timeout=3.0) as client:
            res = client.get("/info")
            if res.status_code < 400:
                return True, f"Motor {name} en línea"
            return False, f"{name} respondió {res.status_code}"
    except Exception as exc:
        if odm_is_remote():
            return False, f"Motor Yoga apagado o no se ve en la LAN ({exc})"
        return False, f"NodeODM no disponible: {exc}"


def image_sensor(path: Path) -> str:
    return "ms" if MS_BAND_RE.search(path.name) else "rgb"


def list_images(folder: Path, sensor: str | None = None) -> list[Path]:
    files = [
        p
        for p in folder.rglob("*")
        if p.is_file()
        and p.suffix.lower() in IMAGE_EXTS
        and (sensor is None or image_sensor(p) == sensor)
    ]
    files.sort()
    return files


def count_by_sensor(paths: list[Path]) -> dict[str, int]:
    counts = {sensor: 0 for sensor in SENSORS}
    for path in paths:
        counts[image_sensor(path)] += 1
    return counts


def extract_zip(zip_path: Path, dest: Path) -> list[Path]:
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = Path(info.filename).name
            if Path(name).suffix.lower() not in IMAGE_EXTS:
                continue
            if ".." in Path(info.filename).parts:
                continue
            target = dest / name
            target.write_bytes(zf.read(info))
    return list_images(dest)


def resolve_incoming(name: str) -> Path:
    incoming = settings.incoming_dir.resolve()
    incoming.mkdir(parents=True, exist_ok=True)
    target = (incoming / name).resolve()
    if incoming not in target.parents and target != incoming:
        raise UserError("La carpeta tiene que estar dentro de data/incoming")
    if not target.exists():
        raise FileNotFoundError(f"No existe data/incoming/{name}")
    return target


def encode_options(options: list[dict]) -> str:
    return json.dumps([{"name": item["name"], "value": item["value"]} for item in options])


def supported_option_names() -> set[str]:
    try:
        with _client(timeout=8.0) as client:
            res = client.get("/options")
            res.raise_for_status()
            return {str(item.get("name")) for item in res.json() if item.get("name")}
    except Exception:
        return set()


def filter_supported_options(options: list[dict]) -> list[dict]:
    known = supported_option_names()
    if not known:
        return options
    return [item for item in options if item["name"] in known]


def create_task(options: list[dict]) -> str:
    # /task/new/init usa multer().none(): solo multipart, no urlencoded.
    payload = encode_options(filter_supported_options(options))
    with _client() as client:
        res = client.post(
            "/task/new/init",
            files={
                "name": (None, "papa-analytics"),
                "options": (None, payload),
            },
        )
        res.raise_for_status()
        data = res.json()
    if data.get("error"):
        raise RuntimeError(f"NodeODM init: {data['error']}")
    uuid = data.get("uuid")
    if not uuid:
        raise RuntimeError(f"NodeODM no devolvió uuid: {data}")
    return str(uuid)


def applied_option_names(info: dict) -> set[str]:
    return {str(item.get("name")) for item in (info.get("options") or []) if isinstance(item, dict)}


def assert_preset_applied(info: dict, options: list[dict]) -> None:
    applied = applied_option_names(info)
    sent = {item["name"] for item in filter_supported_options(options)}
    must = sent & {"fast-orthophoto", "dsm", "matcher-neighbors"}
    missing = must - applied
    if missing:
        raise RuntimeError(
            f"NodeODM no aplicó el preset ({', '.join(sorted(missing))}). "
            f"Opciones activas: {sorted(applied)}"
        )


def downscale_jpegs(paths: list[Path], max_edge: int = 2048) -> int:
    """Reduce el lado largo conservando EXIF/GPS. Este NodeODM no tiene resize-to."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    changed = 0
    for path in paths:
        if path.suffix.lower() not in {".jpg", ".jpeg"}:
            continue
        with Image.open(path) as image:
            if max(image.size) <= max_edge:
                continue
            exif = image.info.get("exif")
            rgb = image.convert("RGB")
            rgb.thumbnail((max_edge, max_edge), Image.Resampling.BILINEAR)
            save = {"format": "JPEG", "quality": 88}
            if exif:
                save["exif"] = exif
            rgb.save(path, **save)
            changed += 1
    return changed


def task_output(odm_uuid: str) -> list[str]:
    with _client(timeout=30.0) as client:
        res = client.get(f"/task/{odm_uuid}/output")
        res.raise_for_status()
        data = res.json()
    return data if isinstance(data, list) else []


def explain_failure(odm_uuid: str, fallback: str = "") -> str:
    try:
        lines = task_output(odm_uuid)
    except Exception:
        return fallback or "Falló el procesamiento del vuelo"
    interesting: list[str] = []
    for line in lines:
        text = str(line).strip()
        if any(token in text for token in ("[ERROR]", "Killed", "out of memory", "OOM", "No space")):
            interesting.append(text.replace("[ERROR]", "").strip())
    if not interesting:
        return fallback or "Falló el procesamiento del vuelo"
    last = interesting[-1]
    if any("Killed" in item for item in interesting[-8:]):
        return (
            f"NodeODM se quedó sin RAM (el kernel mató el proceso). {last} "
            "Usá el preset Rápido o Notebook (fast-orthophoto) y no abras otras apps."
        )[:700]
    return last[:700]


def upload_images(odm_uuid: str, paths: list[Path]) -> None:
    with _client(timeout=600.0) as client:
        for path in paths:
            with path.open("rb") as handle:
                res = client.post(
                    f"/task/new/upload/{odm_uuid}",
                    files={"images": (path.name, handle, "application/octet-stream")},
                )
                res.raise_for_status()


def commit_task(odm_uuid: str) -> None:
    with _client() as client:
        res = client.post(f"/task/new/commit/{odm_uuid}")
        res.raise_for_status()


def task_info(odm_uuid: str) -> dict:
    with _client() as client:
        res = client.get(f"/task/{odm_uuid}/info")
        res.raise_for_status()
        return res.json()


def cancel_task(odm_uuid: str) -> None:
    with _client() as client:
        client.post("/task/cancel", data={"uuid": odm_uuid})


def download_asset(odm_uuid: str, asset: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with _client(timeout=1200.0) as client:
        with client.stream("GET", f"/task/{odm_uuid}/download/{asset}") as res:
            res.raise_for_status()
            with dest.open("wb") as out:
                for chunk in res.iter_bytes(1024 * 1024):
                    out.write(chunk)
    if dest.stat().st_size < 512:
        text = dest.read_text(errors="ignore")
        dest.unlink(missing_ok=True)
        raise RuntimeError(text or f"Asset {asset} vacío")
    return dest


def _zip_member(names: list[str], *suffixes: str) -> str | None:
    normalized = [name.replace("\\", "/") for name in names]
    for suffix in suffixes:
        for original, name in zip(names, normalized, strict=True):
            if name == suffix or name.endswith("/" + suffix):
                return original
    return None


def extract_rasters_from_zip(zip_path: Path, dest_dir: Path) -> tuple[Path, Path | None]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        names = archive.namelist()
        rgb_name = _zip_member(names, "odm_orthophoto/odm_orthophoto.tif", "odm_orthophoto.tif")
        if not rgb_name:
            raise RuntimeError("all.zip no incluye el ortomosaico")
        rgb = dest_dir / "odm_orthophoto.tif"
        rgb.write_bytes(archive.read(rgb_name))
        dsm_name = _zip_member(names, "odm_dem/dsm.tif", "dsm.tif")
        dsm = None
        if dsm_name:
            dsm = dest_dir / "odm_dsm.tif"
            dsm.write_bytes(archive.read(dsm_name))
    return rgb, dsm


def fetch_odm_rasters(odm_uuid: str, dest_dir: Path) -> tuple[Path, Path | None]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    archive = dest_dir / "odm_all.zip"
    try:
        download_asset(odm_uuid, "all.zip", archive)
        return extract_rasters_from_zip(archive, dest_dir)
    finally:
        archive.unlink(missing_ok=True)


def normalize_info(info: dict) -> tuple[str, float, str]:
    raw = info.get("status") or {}
    code = raw.get("code") if isinstance(raw, dict) else raw
    status = ODM_STATUSES.get(int(code or 0), "running")
    progress = float(info.get("progress") or 0)
    message = ""
    if isinstance(raw, dict):
        message = str(raw.get("errorMessage") or raw.get("message") or "")
    if not message:
        message = str(info.get("output") or "")[-240:]
    return status, progress, message
