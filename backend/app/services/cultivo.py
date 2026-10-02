"""Lote efectivo, canopia, diferencia entre vuelos, desecación y dosis."""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import rasterio
import shapefile
from pyproj import CRS, Transformer
from rasterio.enums import Resampling
from rasterio.features import shapes
from rasterio.warp import reproject
from shapely.geometry import shape as to_shape
from shapely.ops import transform, unary_union

from app.models import Project, Zone
from app.services.cog import to_cog
from app.services.zonal import area_from_geojson, as_geometry
from app.services.zoning import INDEX_LABELS, SOIL_FIXED, _read_sample, _to_wgs84_mapping, clip_mask

STILL_GREEN_NDRE = 0.2
WGS84_PRJ = 'GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]]'


def _shrink(geom, meters: float):
    centroid = geom.centroid
    local = CRS.from_proj4(
        f"+proj=aeqd +lat_0={centroid.y} +lon_0={centroid.x} +datum=WGS84 +units=m"
    )
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True).transform
    inverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True).transform
    shrunk = transform(inverse, transform(forward, geom).buffer(-abs(meters)))
    if shrunk.is_empty:
        raise ValueError("El margen se come el lote. Usá menos metros.")
    return shrunk


def analysis_geometry(zones: list[Zone], buffer_m: float = 0) -> dict | None:
    boundary = next((zone for zone in zones if (zone.role or "") == "boundary"), None)
    if boundary is None:
        return None
    geom = to_shape(as_geometry(json.loads(boundary.geojson)))
    if buffer_m and buffer_m > 0:
        geom = _shrink(geom, buffer_m)
    holes = [
        to_shape(as_geometry(json.loads(zone.geojson)))
        for zone in zones
        if (zone.role or "") == "exclusion"
    ]
    if holes:
        geom = geom.difference(unary_union(holes))
    if geom.is_empty:
        raise ValueError("El lote efectivo quedó vacío. Revisá el margen y las exclusiones.")
    return json.loads(json.dumps(geom.__geo_interface__))


def canopy_percent(path: str | Path, kind: str, clip: dict | None) -> float:
    soil = SOIL_FIXED.get(kind)
    if soil is None:
        raise ValueError("La canopia se mide con VARI o NDVI")
    with rasterio.open(path) as src:
        data, tfm, _, _ = _read_sample(src)
        valid = clip_mask(src, data, tfm, clip)
    total = int(valid.sum())
    if total == 0:
        raise ValueError("No hay píxeles del lote para medir la canopia")
    veg = int((valid & (data >= soil)).sum())
    return float(veg / total * 100.0)


def index_mean(path: str | Path, clip: dict | None) -> float:
    """Promedio del índice en el lote efectivo, suelo incluido."""
    with rasterio.open(path) as src:
        data, tfm, _, _ = _read_sample(src)
        valid = clip_mask(src, data, tfm, clip)
    if not valid.any():
        raise ValueError("No hay píxeles del lote para el promedio")
    return float(data[valid].mean())


def series_key(cog_path: str, file_bytes: int, clip: dict | None) -> str:
    """Cambia si se regenera el índice o si cambian el lote, el margen o las exclusiones."""
    raw = json.dumps({"path": cog_path, "bytes": file_bytes, "clip": clip}, sort_keys=True)
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _aligned_pair(newer_path: str, older_path: str, clip: dict | None):
    with rasterio.open(newer_path) as newer:
        data, tfm, _, _ = _read_sample(newer, max_dim=800)
        valid = clip_mask(newer, data, tfm, clip)
        crs = newer.crs
    with rasterio.open(older_path) as older:
        aligned = np.full(data.shape, np.nan, dtype=np.float32)
        reproject(
            source=rasterio.band(older, 1),
            destination=aligned,
            src_transform=older.transform,
            src_crs=older.crs,
            src_nodata=older.nodata,
            dst_transform=tfm,
            dst_crs=crs,
            dst_nodata=np.nan,
            resampling=Resampling.average,
        )
    both = valid & np.isfinite(data) & np.isfinite(aligned)
    if int(valid.sum()) == 0 or int(both.sum()) / max(int(valid.sum()), 1) < 0.02:
        raise ValueError("Esos vuelos casi no se pisan. Compará fechas del mismo lote.")
    return data, aligned, both, tfm, crs


def write_difference(newer_path: str, older_path: str, dst: Path, clip: dict | None) -> dict:
    data, aligned, both, tfm, crs = _aligned_pair(newer_path, older_path, clip)
    diff = np.full(data.shape, -9999.0, dtype=np.float32)
    diff[both] = data[both] - aligned[both]
    raw = dst.with_name(f"{dst.stem}_raw.tif")
    raw.parent.mkdir(parents=True, exist_ok=True)
    profile = {
        "driver": "GTiff",
        "height": diff.shape[0],
        "width": diff.shape[1],
        "count": 1,
        "dtype": "float32",
        "crs": crs,
        "transform": tfm,
        "nodata": -9999.0,
        "compress": "deflate",
    }
    with rasterio.open(raw, "w", **profile) as out:
        out.write(diff, 1)
    to_cog(raw, dst)
    raw.unlink(missing_ok=True)
    values = diff[both]
    return {
        "mean": float(np.mean(values)),
        "gain_pct": float((values > 0.02).sum() / values.size * 100.0),
        "loss_pct": float((values < -0.02).sum() / values.size * 100.0),
    }


def desiccation(newer_path: str, older_path: str, clip: dict | None) -> dict:
    data, aligned, both, tfm, crs = _aligned_pair(newer_path, older_path, clip)
    drop = float(np.mean(aligned[both]) - np.mean(data[both]))
    green = both & (data >= STILL_GREEN_NDRE)
    green_n = int(green.sum())
    both_n = int(both.sum())
    pct = float(green_n / both_n * 100.0) if both_n else 0.0
    geom = None
    area_ha = 0.0
    if green_n:
        mask = green.astype(np.uint8)
        parts = [
            to_shape(geom)
            for geom, val in shapes(mask, mask=mask == 1, transform=tfm)
            if int(val) == 1
        ]
        if parts:
            merged = unary_union(parts).buffer(0)
            if not merged.is_empty:
                geom = _to_wgs84_mapping(merged, crs)
                _, area_ha = area_from_geojson(geom)
    return {
        "ndre_drop": drop,
        "still_green_pct": pct,
        "still_green_ha": area_ha,
        "still_green_geojson": geom,
    }


def vra_zip(zones: list[Zone], price: float | None = None) -> bytes:
    import tempfile

    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    if not classes:
        raise ValueError("Generá las zonas antes de exportar la dosis")
    with tempfile.TemporaryDirectory() as folder:
        path = str(Path(folder) / "dosis")
        writer = shapefile.Writer(path, shapeType=shapefile.POLYGON)
        writer.field("NOMBRE", "C", size=40)
        writer.field("HA", "N", size=12, decimal=3)
        writer.field("DOSIS", "N", size=12, decimal=2)
        writer.field("TOTAL", "N", size=12, decimal=2)
        writer.field("COSTO", "N", size=14, decimal=2)
        for zone in classes:
            geom = to_shape(as_geometry(json.loads(zone.geojson)))
            polygons = [geom] if geom.geom_type == "Polygon" else list(getattr(geom, "geoms", []))
            parts = []
            for poly in polygons:
                if poly.geom_type != "Polygon":
                    continue
                parts.append([[float(x), float(y)] for x, y in poly.exterior.coords])
            if not parts:
                continue
            writer.poly(parts)
            dose = float(zone.dose or 0)
            total = dose * zone.area_ha
            cost = round(total * price, 2) if price is not None else None
            writer.record(zone.name[:40], round(zone.area_ha, 3), dose, round(total, 2), cost)
        writer.close()
        Path(path).with_suffix(".prj").write_text(WGS84_PRJ, encoding="ascii")
        pack = io.BytesIO()
        with zipfile.ZipFile(pack, "w", zipfile.ZIP_DEFLATED) as archive:
            for suffix in (".shp", ".shx", ".dbf", ".prj"):
                archive.write(path + suffix, arcname=f"dosis{suffix}")
        return pack.getvalue()


DOSE_UNITS = ("kg", "L")


def dose_total(zones: list[Zone]) -> float:
    return float(
        sum((zone.dose or 0) * zone.area_ha for zone in zones if (zone.role or "") == "vari_class")
    )


def dose_cost(zones: list[Zone], price: float | None) -> tuple[float | None, float | None]:
    """Costo de la prescripción y costo por hectárea de las zonas de clase."""
    if price is None:
        return None, None
    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    total = dose_total(classes) * price
    area = sum(zone.area_ha for zone in classes)
    return total, (total / area if area > 0 else None)


def field_label(kind: str) -> str:
    return INDEX_LABELS.get(kind, kind.upper())
