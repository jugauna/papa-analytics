from __future__ import annotations

import logging
from pathlib import Path

from app.core.config import settings
from app.core.errors import UserError
from app.models import Layer
from app.schemas import LayerOut
from app.services.cog import inspect_raster, titiler_file_url
from app.services.flight import gsd_cm

log = logging.getLogger("layers")

# Productos del cosido. Al abrir el proyecto, el lado que no procesó los toma del disco compartido.
STITCH_KINDS = ("orthomosaic", "dsm", "multispectral")
# Índices calculados. El archivo queda en el disco compartido; la otra base los registra al abrir.
INDEX_KINDS = ("vari", "tgi", "ndvi", "ndre")


KIND_FILES = {
    "orthomosaic": "orthomosaic_cog.tif",
    "dsm": "dsm_cog.tif",
    "vari": "vari_cog.tif",
    "tgi": "tgi_cog.tif",
    "ndvi": "ndvi_cog.tif",
    "ndre": "ndre_cog.tif",
    "multispectral": "multispectral_cog.tif",
    "difference": "difference_cog.tif",
}


def extra_qs(layer: Layer) -> str:
    if layer.kind == "difference":
        span = max(abs(layer.value_min), abs(layer.value_max), 0.05)
        return f"rescale={-span},{span}&colormap_name=rdylgn"
    if layer.kind in {"vari", "tgi", "ndvi", "ndre"}:
        lo, hi = layer.value_min, layer.value_max
        if lo == hi:
            hi = lo + 0.1
        return f"rescale={lo},{hi}&colormap_name=rdylgn"
    if layer.kind == "dsm":
        lo, hi = layer.value_min, layer.value_max
        if lo == hi:
            hi = lo + 1
        return f"rescale={lo},{hi}&colormap_name=viridis"
    if layer.kind == "multispectral":
        lo, hi = layer.value_min, layer.value_max
        if lo == hi:
            hi = lo + 0.1
        # Falso color NIR-R-G: la vegetación sana se ve roja.
        return f"bidx=4&bidx=2&bidx=1&rescale={lo},{hi}"
    return "bidx=1&bidx=2&bidx=3"


def layer_out(layer: Layer, _titiler_public: str = "") -> LayerOut:
    filename = Path(layer.cog_path).name
    file_url = titiler_file_url(settings.backend_public_url, layer.project_id, filename)
    extra = extra_qs(layer)
    tiles = "/tiles"
    tile_url = (
        f"{tiles}/cog/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png"
        f"?url={file_url}&{extra}"
        if extra
        else f"{tiles}/cog/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png?url={file_url}"
    )
    preview_url = f"{tiles}/cog/preview.png?url={file_url}&max_size=1024"
    if extra:
        preview_url = f"{preview_url}&{extra}"
    return LayerOut(
        id=layer.id,
        project_id=layer.project_id,
        kind=layer.kind,
        filename=layer.filename,
        cog_path=layer.cog_path,
        crs=layer.crs,
        bounds=[layer.west, layer.south, layer.east, layer.north],
        width=layer.width,
        height=layer.height,
        band_count=layer.band_count,
        value_min=layer.value_min,
        value_max=layer.value_max,
        gsd_cm=layer.gsd_cm,
        file_bytes=layer.file_bytes or 0,
        tile_url=tile_url,
        preview_url=preview_url,
        created_at=layer.created_at,
    )


def fill_missing_layer_stats(db, layers: list[Layer]) -> None:
    dirty = False
    for layer in layers:
        path = Path(layer.cog_path) if layer.cog_path else None
        if layer.gsd_cm is None and path:
            layer.gsd_cm = gsd_cm(path)
            dirty = True
        if not layer.file_bytes and path and path.exists():
            layer.file_bytes = path.stat().st_size
            dirty = True
    if dirty:
        db.commit()


def upsert_layer(db, project_id: str, kind: str, cog_path: Path, filename: str) -> Layer:
    meta = inspect_raster(cog_path)
    existing = (
        db.query(Layer)
        .filter(Layer.project_id == project_id, Layer.kind == kind)
        .one_or_none()
    )
    if existing:
        layer = existing
    else:
        layer = Layer(project_id=project_id, kind=kind)
        db.add(layer)
    layer.filename = filename
    layer.cog_path = str(cog_path)
    layer.crs = meta["crs"]
    layer.west = meta["west"]
    layer.south = meta["south"]
    layer.east = meta["east"]
    layer.north = meta["north"]
    layer.width = meta["width"]
    layer.height = meta["height"]
    layer.band_count = meta["band_count"]
    layer.value_min = meta["value_min"]
    layer.value_max = meta["value_max"]
    if kind == "multispectral":
        from app.services.multispectral import band_percentiles

        layer.value_min, layer.value_max = band_percentiles(cog_path)
    layer.gsd_cm = gsd_cm(cog_path)
    layer.file_bytes = Path(cog_path).stat().st_size if Path(cog_path).exists() else 0
    db.flush()
    return layer


_ADOPT_EVERY = 60.0
_adopted: dict[str, float] = {}


def adopt_shared_rasters(db, project_id: str, force: bool = False) -> None:
    """Registra los rasters que dejó en el disco compartido la otra instalación.

    Recorre el Samba: como mucho una vez por minuto por proyecto, salvo `force`.
    """
    import time

    now = time.monotonic()
    if not force and now - _adopted.get(project_id, -_ADOPT_EVERY) < _ADOPT_EVERY:
        return
    _adopted[project_id] = now
    folder = settings.projects_dir / project_id
    if not folder.is_dir():
        return
    existing = {
        layer.kind: layer
        for layer in db.query(Layer).filter(Layer.project_id == project_id)
    }
    changed = False
    for kind in STITCH_KINDS + INDEX_KINDS:
        path = folder / KIND_FILES[kind]
        if not path.is_file():
            continue
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if size <= 0:
            continue
        current = existing.get(kind)
        if current and current.file_bytes == size and Path(current.cog_path) == path:
            continue
        try:
            upsert_layer(db, project_id, kind, path, path.name)
            changed = True
        except Exception:
            log.warning("No se pudo registrar %s del proyecto %s", kind, project_id, exc_info=True)
    if changed:
        db.commit()


RGB_INDICES = {"vari", "tgi"}
MS_INDICES = {"ndvi", "ndre"}


def check_index_request(project, kinds: list[str]) -> list[str]:
    """Los índices pedidos, validados contra las capas que tiene el proyecto."""
    has_rgb = any(layer.kind == "orthomosaic" for layer in project.layers)
    has_ms = any(layer.kind == "multispectral" for layer in project.layers)
    wanted = [k.lower() for k in kinds] or ["vari"]
    for kind in wanted:
        if kind not in RGB_INDICES | MS_INDICES:
            raise UserError(f"Índice no soportado: {kind}")
        if kind in MS_INDICES and not has_ms:
            raise UserError("Hace falta el ortomosaico multiespectral")
        if kind in RGB_INDICES and not has_rgb:
            raise UserError("Importá un ortomosaico RGB primero")
    return wanted


def compute_indices(project_id: str, kinds: list[str]) -> list[dict]:
    from app.core.db import SessionLocal
    from app.services.cog import project_dir
    from app.services.indices import compute_index
    from app.services.store import load_project

    db = SessionLocal()
    try:
        project = load_project(db, project_id)
        check_index_request(project, kinds)
        sources = {layer.kind: layer.cog_path for layer in project.layers}
        folder = project_dir(settings.data_dir, project.id)
        created: list[Layer] = []
        for kind in kinds:
            source = sources["multispectral" if kind in MS_INDICES else "orthomosaic"]
            cog_path = compute_index(source, folder / KIND_FILES[kind], kind)
            created.append(upsert_layer(db, project.id, kind, cog_path, KIND_FILES[kind]))
        db.commit()
        for layer in created:
            db.refresh(layer)
        return [layer_out(layer).model_dump(mode="json") for layer in created]
    finally:
        db.close()
