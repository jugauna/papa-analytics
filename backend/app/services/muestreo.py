"""Puntos de muestreo por zona, para el recorredor."""

from __future__ import annotations

import json
from xml.sax.saxutils import escape

import numpy as np
import shapely
from shapely.geometry import shape as to_shape
from shapely.ops import transform, unary_union

from app.models import Zone
from app.services.cultivo import analysis_geometry
from app.services.geo import local_projection
from app.services.zonal import as_geometry
from app.core.errors import UserError

# El punto queda al menos a estos metros del borde de la zona, si la zona da.
INSET_M = 5.0
# Un parche más chico que esto (5 x 5 m) no es un lugar para muestrear: es ruido del índice.
MIN_PATCH_M2 = 25.0
CANDIDATES = 2000
# Tope de la grilla de candidatos sobre la caja de la zona. Sin tope, una zona de pocos parches
# chicos en puntas opuestas de un lote grande (poco suelo en un lote verde) pedía miles de
# millones de candidatos y el muestreo llenaba la memoria del servidor.
MAX_GRID = 200_000
# Peso de la distancia al borde frente a la distancia entre puntos. Más alto, más pegado al borde.
EDGE_WEIGHT = 3.0


def spread_points(geom, count: int) -> list[tuple[float, float]]:
    """Puntos adentro del polígono, lejos del borde y lejos entre sí. Siempre los mismos."""
    if geom.is_empty or count <= 0:
        return []
    minx, miny, maxx, maxy = geom.bounds
    step = max((geom.area / CANDIDATES) ** 0.5, ((maxx - minx) * (maxy - miny) / MAX_GRID) ** 0.5, 0.5)
    xs, ys = np.meshgrid(np.arange(minx + step / 2, maxx, step), np.arange(miny + step / 2, maxy, step))
    xs, ys = xs.ravel(), ys.ravel()
    shapely.prepare(geom)
    inside = shapely.contains_xy(geom, xs, ys)
    xs, ys = xs[inside], ys[inside]
    if xs.size < count:
        # Parches más chicos que el paso de la grilla: un punto adentro de cada uno, de mayor a menor.
        parts = sorted(getattr(geom, "geoms", [geom]), key=lambda part: part.area, reverse=True)
        extra = [part.representative_point() for part in parts[: count - xs.size]]
        xs = np.concatenate([xs, [point.x for point in extra]])
        ys = np.concatenate([ys, [point.y for point in extra]])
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
        raise UserError("Marcá o detectá el lote antes de sugerir puntos")
    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    if not classes:
        raise UserError("Generá las zonas antes de sugerir puntos")
    lot_shape = to_shape(lot)
    forward, inverse = local_projection(lot_shape)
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
