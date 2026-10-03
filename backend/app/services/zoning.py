from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.features import geometry_mask, shapes
from rasterio.transform import Affine
from rasterio.warp import transform_geom
from shapely.geometry import Polygon, mapping, shape
from shapely.ops import transform, unary_union
from pyproj import Transformer

from app.services.zonal import area_from_geojson, as_geometry
from app.core.errors import UserError

SOIL_MAX = 0.02
NDVI_SOIL = 0.2
MIN_AREA_M2 = 80.0
MAX_DIM = 800

INDEX_KINDS = ("vari", "tgi", "ndvi", "ndre")
INDEX_LABELS = {"vari": "VARI", "tgi": "TGI", "ndvi": "NDVI", "ndre": "NDRE"}
# None: el corte de suelo sale del lote (cuartil bajo). No se usa la tabla de NDVI.
SOIL_FIXED = {"vari": SOIL_MAX, "tgi": None, "ndvi": NDVI_SOIL, "ndre": None}

VARI_CLASSES = (
    ("suelo", "Suelo", "#c4a574"),
    ("debil", "Débil", "#e4c44a"),
    ("media", "Media", "#7cb342"),
    ("vigorosa", "Vigorosa", "#1b7a3d"),
)


def _to_src_geom(geojson: dict, crs) -> dict:
    geom = as_geometry(geojson)
    if not crs or str(crs) in {"EPSG:4326", "OGC:CRS84"}:
        return geom
    return transform_geom("EPSG:4326", crs, geom)


def to_wgs84_mapping(geom, crs) -> dict:
    if not crs or str(crs) in {"EPSG:4326", "OGC:CRS84"}:
        return mapping(geom)
    transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    return mapping(transform(transformer.transform, geom))


def read_sample(src: rasterio.io.DatasetReader, max_dim: int = MAX_DIM):
    out_h = min(src.height, max_dim)
    out_w = max(1, int(round(src.width * out_h / max(src.height, 1))))
    scale_x = src.width / out_w
    scale_y = src.height / out_h
    tfm = src.transform * Affine.scale(scale_x, scale_y)
    data = src.read(1, out_shape=(out_h, out_w), resampling=Resampling.average).astype(np.float32)
    return data, tfm, out_h, out_w


def clip_mask(src, data, transform, clip: dict | None) -> np.ndarray:
    nodata = src.nodata
    valid = np.isfinite(data)
    if nodata is not None:
        valid &= data != nodata
    if clip:
        outside = geometry_mask(
            [_to_src_geom(clip, src.crs)],
            out_shape=data.shape,
            transform=transform,
            invert=False,
        )
        valid &= ~outside
    return valid


def _soil_cut(finite: np.ndarray, kind: str) -> float:
    fixed = SOIL_FIXED[kind]
    if fixed is not None:
        return float(fixed)
    return float(np.quantile(finite, 0.25))


def index_breaks(values: np.ndarray, kind: str = "vari") -> list[float]:
    if kind not in INDEX_KINDS:
        raise UserError(f"Índice no soportado: {kind}")
    finite = values[np.isfinite(values)]
    fixed = SOIL_FIXED[kind]
    if finite.size == 0:
        soil = 0.0 if fixed is None else fixed
        return [-1.0, soil, soil + 0.05, soil + 0.1, 1.0]
    lo = float(np.min(finite))
    hi = float(np.max(finite))
    if hi <= lo:
        hi = lo + 1e-3
    soil = min(max(_soil_cut(finite, kind), lo), hi)
    if soil >= hi:
        soil = lo + (hi - lo) * 0.25
    veg = finite[finite >= soil]
    if veg.size >= 30 and float(np.max(veg)) > soil:
        t1, t2 = np.quantile(veg, [1 / 3, 2 / 3])
        t1 = float(min(max(float(t1), soil), hi))
        t2 = float(min(max(float(t2), t1), hi))
        if t2 <= t1:
            t2 = min(hi, t1 + (hi - t1) * 0.5)
        return [lo, soil, t1, t2, hi]
    if fixed is not None:
        return [lo, soil, soil, soil, hi]
    q1, q2, q3 = np.quantile(finite, [0.25, 0.5, 0.75])
    return [lo, float(q1), float(q2), float(q3), hi]


def vari_breaks(values: np.ndarray) -> list[float]:
    return index_breaks(values, "vari")


def classify(data: np.ndarray, valid: np.ndarray, breaks: list[float]) -> np.ndarray:
    out = np.zeros(data.shape, dtype=np.uint8)
    last = len(breaks) - 2
    for idx in range(last + 1):
        lo, hi = breaks[idx], breaks[idx + 1]
        if idx == last:
            sel = valid & (data >= lo)
        else:
            sel = valid & (data >= lo) & (data < hi)
        out[sel] = idx + 1
    return out


READINGS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "barbecho": (
        ("suelo", "Suelo", "#c4a574"),
        ("maleza", "Maleza", "#d85a30"),
    ),
    "pastizal": (
        ("suelo", "Suelo", "#c4a574"),
        ("ralo", "Cubierta rala", "#e4c44a"),
        ("cubierto", "Cubierta densa", "#1b7a3d"),
    ),
    "papa": (
        ("suelo", "Suelo", "#c4a574"),
        ("emergencia", "Emergencia", "#e4c44a"),
        ("lomos", "Lomos", "#1b7a3d"),
    ),
}

READING_TITLES = {
    "barbecho": "Malezas en barbecho",
    "pastizal": "Malezas en pastizal",
    "papa": "Papa",
}


def _zones_from_classes(
    src,
    data: np.ndarray,
    valid: np.ndarray,
    tfm,
    classes: tuple[tuple[str, str, str], ...] | tuple[tuple[str, str, str], ...],
    breaks: list[float],
    description_prefix: str = "",
    index_label: str = "VARI",
) -> list[dict]:
    classed = classify(data, valid, breaks)
    px = abs(tfm.a)
    py = abs(tfm.e)
    simplify = max(px, py) * 1.6
    created: list[dict] = []
    for value, (key, name, color) in enumerate(classes, start=1):
        geoms = [
            shape(geom)
            for geom, val in shapes(classed, mask=classed == value, transform=tfm)
            if int(val) == value
        ]
        if not geoms:
            continue
        merged = unary_union(geoms).buffer(0)
        if merged.is_empty:
            continue
        if simplify > 0:
            merged = merged.simplify(simplify, preserve_topology=True)
        wgs = to_wgs84_mapping(merged, src.crs)
        area_m2, area_ha = area_from_geojson(wgs)
        if area_m2 < MIN_AREA_M2:
            continue
        lo, hi = breaks[value - 1], breaks[value]
        prefix = f"{description_prefix} · " if description_prefix else ""
        created.append(
            {
                "name": name,
                "role": "vari_class",
                "class_key": key,
                "color": color,
                "description": f"{prefix}{index_label} {lo:.3f} – {hi:.3f}",
                "geojson": wgs,
                "area_m2": area_m2,
                "area_ha": area_ha,
                "min": lo,
                "max": hi,
            }
        )
    return created


def auto_index_zones(path: str | Path, kind: str = "vari", clip: dict | None = None) -> list[dict]:
    if kind not in INDEX_KINDS:
        raise UserError(f"Índice no soportado: {kind}")
    label = INDEX_LABELS[kind]
    with rasterio.open(path) as src:
        data, tfm, _, _ = read_sample(src)
        valid = clip_mask(src, data, tfm, clip)
        if not np.any(valid):
            raise UserError(f"No hay píxeles {label} dentro del lote")
        breaks = index_breaks(data[valid], kind)
        return _zones_from_classes(
            src, data, valid, tfm, VARI_CLASSES, breaks, index_label=label
        )


def auto_vari_zones(vari_path: str | Path, clip: dict | None = None) -> list[dict]:
    return auto_index_zones(vari_path, "vari", clip)


def _reading_breaks(key: str, values: np.ndarray) -> list[float]:
    finite = values[np.isfinite(values)]
    lo = float(np.min(finite))
    hi = float(np.max(finite))
    if hi <= lo:
        hi = lo + 1e-3
    soil = min(max(SOIL_MAX, lo), hi)
    if soil >= hi:
        soil = lo + (hi - lo) * 0.5
    veg = finite[finite >= SOIL_MAX]
    if key == "barbecho":
        return [lo, soil, hi]
    if veg.size >= 30:
        cut = float(np.median(veg) if key == "pastizal" else np.quantile(veg, 0.4))
    else:
        cut = soil + (0.08 if key == "pastizal" else 0.06)
    span = hi - soil
    cut = min(max(cut, soil + span * 0.05), soil + span * 0.95)
    return [lo, soil, cut, hi]


def reading_zones(vari_path: str | Path, key: str, clip: dict | None = None) -> list[dict]:
    if key not in READINGS:
        raise UserError(f"Lectura no soportada: {key}")
    path = Path(vari_path)
    with rasterio.open(path) as src:
        data, tfm, _, _ = read_sample(src)
        valid = clip_mask(src, data, tfm, clip)
        if not np.any(valid):
            raise UserError("No hay píxeles VARI dentro del lote")
        breaks = _reading_breaks(key, data[valid])
        classes = READINGS[key]
        if len(breaks) != len(classes) + 1:
            raise UserError("Los cortes de la lectura no coinciden con las clases")
        return _zones_from_classes(
            src, data, valid, tfm, classes, breaks, READING_TITLES[key]
        )


def auto_boundary(raster_path: str | Path, kind: str = "vari") -> dict:
    if kind not in INDEX_KINDS:
        raise UserError(f"Índice no soportado: {kind}")
    label = INDEX_LABELS[kind]
    with rasterio.open(raster_path) as src:
        data, tfm, _, _ = read_sample(src)
        valid = clip_mask(src, data, tfm, None)
        finite = data[valid]
        soil = _soil_cut(finite, kind) if finite.size else (SOIL_FIXED[kind] or 0.0)
        veg = valid & np.isfinite(data) & (data >= soil)
        if not np.any(veg):
            raise UserError("No hay vegetación para delimitar el lote")
        mask = veg.astype(np.uint8)
        geoms = [
            shape(geom)
            for geom, val in shapes(mask, mask=mask == 1, transform=tfm)
            if int(val) == 1
        ]
        if not geoms:
            raise UserError("No hay vegetación para delimitar el lote")
        merged = max(geoms, key=lambda geom: geom.area)
        px = abs(tfm.a)
        py = abs(tfm.e)
        simplify = max(px, py) * 1.6
        if simplify > 0:
            merged = merged.simplify(simplify, preserve_topology=True)
        if merged.is_empty:
            raise UserError("No hay vegetación para delimitar el lote")
        if merged.geom_type == "MultiPolygon":
            merged = max(merged.geoms, key=lambda geom: geom.area)
        if merged.geom_type == "Polygon" and merged.interiors:
            merged = Polygon(merged.exterior)
        wgs = to_wgs84_mapping(merged, src.crs)
        area_m2, area_ha = area_from_geojson(wgs)
        if area_m2 < MIN_AREA_M2:
            raise UserError("El polígono de vegetación es demasiado chico")
        return {
            "name": "LOTE",
            "role": "boundary",
            "class_key": "auto",
            "color": "#ffffff",
            "description": f"Límite por vegetación {label}",
            "geojson": wgs,
            "area_m2": area_m2,
            "area_ha": area_ha,
        }


def class_rows_from_breaks(breaks: list[float]) -> list[tuple[str, float, float]]:
    rows = []
    for i, (_key, name, _color) in enumerate(VARI_CLASSES):
        rows.append((name, breaks[i], breaks[i + 1] + (1e-6 if i == 3 else 0)))
    return rows
