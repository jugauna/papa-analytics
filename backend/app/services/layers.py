from __future__ import annotations

from pathlib import Path

from app.core.config import settings
from app.models import Layer
from app.schemas import LayerOut
from app.services.cog import inspect_raster, titiler_file_url
from app.services.flight import gsd_cm


KIND_FILES = {
    "orthomosaic": "orthomosaic_cog.tif",
    "dsm": "dsm_cog.tif",
    "vari": "vari_cog.tif",
    "tgi": "tgi_cog.tif",
    "multispectral": "multispectral_cog.tif",
}


def extra_qs(layer: Layer) -> str:
    if layer.kind in {"vari", "tgi"}:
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
