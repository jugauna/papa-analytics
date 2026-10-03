from __future__ import annotations

import json
import re
from pathlib import Path

from rasterstats import zonal_stats
import rasterio
from shapely.geometry import mapping, shape
from shapely.ops import transform, unary_union
from pyproj import Geod, Transformer
from app.core.errors import UserError


geod = Geod(ellps="WGS84")


def _to_wgs84(geom, crs: str | None):
    if not crs or crs in {"EPSG:4326", "OGC:CRS84"}:
        return geom
    transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    return transform(transformer.transform, geom)


def area_from_geojson(geojson: dict, src_crs: str | None = None) -> tuple[float, float]:
    geom = shape(as_geometry(geojson))
    if geom.is_empty:
        return 0.0, 0.0
    geom = _to_wgs84(geom, src_crs)
    area_m2 = abs(geod.geometry_area_perimeter(geom)[0])
    return float(area_m2), float(area_m2 / 10_000.0)


def stats_for_zone(geojson: dict, raster_path: str | Path) -> dict:
    geom = shape(as_geometry(geojson))
    with rasterio.open(raster_path) as src:
        nodata = src.nodata if src.nodata is not None else -9999
        if src.crs and src.crs.to_epsg() not in {4326, None}:
            transformer = Transformer.from_crs("EPSG:4326", src.crs, always_xy=True)
            geom = transform(transformer.transform, geom)
    stats = zonal_stats(
        [mapping(geom)],
        str(raster_path),
        stats=["min", "max", "mean", "std", "count"],
        nodata=nodata,
        geojson_out=False,
    )
    row = stats[0] if stats else {}
    return {
        "min": row.get("min"),
        "max": row.get("max"),
        "mean": row.get("mean"),
        "std": row.get("std"),
        "count": int(row.get("count") or 0),
    }


def as_geometry(geojson: dict) -> dict:
    if geojson.get("type") == "Feature":
        return geojson["geometry"]
    if geojson.get("type") == "FeatureCollection":
        geoms = [shape(feat["geometry"]) for feat in geojson.get("features") or [] if feat.get("geometry")]
        if not geoms:
            raise UserError("GeoJSON sin geometría")
        merged = unary_union(geoms)
        if merged.geom_type == "GeometryCollection":
            polys = [g for g in merged.geoms if g.geom_type in {"Polygon", "MultiPolygon"}]
            if not polys:
                raise UserError("GeoJSON sin polígonos")
            merged = unary_union(polys)
        return mapping(merged)
    return geojson


def dumps(geojson: dict) -> str:
    return json.dumps(as_geometry(geojson))


def parse_uploaded_geometry(raw: bytes, filename: str = "") -> dict:
    text = raw.decode("utf-8-sig", errors="replace").strip()
    name = filename.lower()
    if name.endswith(".kml") or text[:20].lstrip().startswith("<"):
        return _parse_kml_polygon(text)
    data = json.loads(text)
    if not isinstance(data, dict):
        raise UserError("GeoJSON inválido")
    return as_geometry(data)


def _parse_kml_polygon(text: str) -> dict:
    blocks = re.findall(r"<coordinates>(.*?)</coordinates>", text, flags=re.I | re.S)
    rings = []
    for block in blocks:
        pts = []
        for pair in re.split(r"\s+", block.strip()):
            if not pair:
                continue
            parts = pair.split(",")
            if len(parts) < 2:
                continue
            pts.append((float(parts[0]), float(parts[1])))
        if len(pts) >= 4:
            rings.append(pts)
    if not rings:
        raise UserError("KML sin polígono")
    if len(rings) == 1:
        return {"type": "Polygon", "coordinates": [rings[0]]}
    return {"type": "MultiPolygon", "coordinates": [[ring] for ring in rings]}


def feature_collection(zones: list) -> dict:
    features = []
    for zone in zones:
        features.append(
            {
                "type": "Feature",
                "properties": {
                    "id": zone.id,
                    "name": zone.name,
                    "role": zone.role,
                    "class_key": zone.class_key,
                    "color": zone.color,
                    "area_ha": zone.area_ha,
                    "description": zone.description,
                },
                "geometry": json.loads(zone.geojson),
            }
        )
    return {"type": "FeatureCollection", "features": features}
