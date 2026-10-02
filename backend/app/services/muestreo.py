"""Puntos de muestreo por zona, para el recorredor."""

from __future__ import annotations

import json
from xml.sax.saxutils import escape

import numpy as np
import shapely
from pyproj import CRS, Transformer
from shapely.geometry import shape as to_shape
from shapely.ops import transform, unary_union

from app.models import Zone
from app.services.cultivo import analysis_geometry
from app.services.zonal import as_geometry

# El punto queda al menos a estos metros del borde de la zona, si la zona da.
INSET_M = 5.0
# Un parche más chico que esto (5 x 5 m) no es un lugar para muestrear: es ruido del índice.
MIN_PATCH_M2 = 25.0
CANDIDATES = 2000
# Peso de la distancia al borde frente a la distancia entre puntos. Más alto, más pegado al borde.
EDGE_WEIGHT = 3.0


def _local(geom):
    centroid = geom.centroid
    local = CRS.from_proj4(
        f"+proj=aeqd +lat_0={centroid.y} +lon_0={centroid.x} +datum=WGS84 +units=m"
    )
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True).transform
    inverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True).transform
    return forward, inverse


def spread_points(geom, count: int) -> list[tuple[float, float]]:
    """Puntos adentro del polígono, lejos del borde y lejos entre sí. Siempre los mismos."""
    if geom.is_empty or count <= 0:
        return []
    minx, miny, maxx, maxy = geom.bounds
    step = max((geom.area / CANDIDATES) ** 0.5, 0.5)
    xs, ys = np.meshgrid(np.arange(minx + step / 2, maxx, step), np.arange(miny + step / 2, maxy, step))
    xs, ys = xs.ravel(), ys.ravel()
    shapely.prepare(geom)
    inside = shapely.contains_xy(geom, xs, ys)
    xs, ys = xs[inside], ys[inside]
    if xs.size == 0:
        point = geom.representative_point()
        return [(point.x, point.y)]
    edge = shapely.distance(shapely.points(xs, ys), geom.boundary)
    chosen = [int(np.argmax(edge))]
    nearest = np.hypot(xs - xs[chosen[0]], ys - ys[chosen[0]])
    while len(chosen) < min(count, xs.size):
        score = np.minimum(nearest, EDGE_WEIGHT * edge)
        score[chosen] = -1
        pick = int(np.argmax(score))
        chosen.append(pick)
        nearest = np.minimum(nearest, np.hypot(xs - xs[pick], ys - ys[pick]))
    return [(float(xs[i]), float(ys[i])) for i in chosen]


def _patches(geom):
    """Se queda con los parches donde se puede caminar. Si no hay, con el más grande."""
    parts = [part for part in getattr(geom, "geoms", [geom]) if part.area > 0]
    if not parts:
        return geom
    big = [part for part in parts if part.area >= MIN_PATCH_M2]
    return unary_union(big) if big else max(parts, key=lambda part: part.area)


def sample_points(zones: list[Zone], buffer_m: float, per_zone: int) -> list[dict]:
    lot = analysis_geometry(zones, buffer_m)
    if lot is None:
        raise ValueError("Marcá o detectá el lote antes de sugerir puntos")
    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    if not classes:
        raise ValueError("Generá las zonas antes de sugerir puntos")
    lot_shape = to_shape(lot)
    forward, inverse = _local(lot_shape)
    lot_m = transform(forward, lot_shape)
    points: list[dict] = []
    for zone in classes:
        geom = transform(forward, to_shape(as_geometry(json.loads(zone.geojson)))).buffer(0)
        geom = geom.intersection(lot_m)
        if geom.is_empty or geom.area <= 0:
            continue
        geom = _patches(geom)
        inner = geom.buffer(-INSET_M)
        target = inner if not inner.is_empty and inner.area > 0 else geom
        for number, (x, y) in enumerate(spread_points(target, per_zone), start=1):
            lon, lat = inverse(x, y)
            points.append(
                {
                    "name": f"{zone.name} {number}",
                    "zone_id": zone.id,
                    "zone": zone.name,
                    "color": zone.color,
                    "lon": round(lon, 7),
                    "lat": round(lat, 7),
                }
            )
    return points


def to_kml(name: str, points: list[dict]) -> str:
    marks = "".join(
        f"<Placemark><name>{escape(p['name'])}</name><description>Zona {escape(p['zone'])}</description>"
        f"<Point><coordinates>{p['lon']},{p['lat']},0</coordinates></Point></Placemark>"
        for p in points
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<name>{escape(name)}</name>{marks}</Document></kml>"
    )


def to_gpx(name: str, points: list[dict]) -> str:
    waypoints = "".join(
        f'<wpt lat="{p["lat"]}" lon="{p["lon"]}"><name>{escape(p["name"])}</name>'
        f"<desc>Zona {escape(p['zone'])}</desc></wpt>"
        for p in points
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<gpx version="1.1" creator="Papa Analytics" xmlns="http://www.topografix.com/GPX/1/1">'
        f"<metadata><name>{escape(name)}</name></metadata>{waypoints}</gpx>"
    )
