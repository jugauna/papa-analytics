"""TC-11: puntos de muestreo por zona."""

import json
import xml.etree.ElementTree as ET

import pytest
from shapely.geometry import Point, box
from shapely.geometry import shape as to_shape
from shapely.ops import unary_union

from app.models import Zone
from app.services.muestreo import _patches, sample_points, spread_points, to_gpx, to_kml

# Lote de unos 88 x 111 m cerca de Balcarce, partido en dos zonas oeste y este.
LOTE = {
    "type": "Polygon",
    "coordinates": [[[-58.3, -37.8], [-58.299, -37.8], [-58.299, -37.799], [-58.3, -37.799], [-58.3, -37.8]]],
}
OESTE = {
    "type": "Polygon",
    "coordinates": [[[-58.3, -37.8], [-58.2995, -37.8], [-58.2995, -37.799], [-58.3, -37.799], [-58.3, -37.8]]],
}
ESTE = {
    "type": "Polygon",
    "coordinates": [[[-58.2995, -37.8], [-58.299, -37.8], [-58.299, -37.799], [-58.2995, -37.799], [-58.2995, -37.8]]],
}


def _zones(with_lot=True, with_classes=True):
    zones = []
    if with_lot:
        zones.append(Zone(id="lote", role="boundary", name="LOTE", geojson=json.dumps(LOTE)))
    if with_classes:
        zones.append(Zone(id="d", role="vari_class", name="Débil", color="#e4c44a", geojson=json.dumps(OESTE)))
        zones.append(Zone(id="v", role="vari_class", name="Vigorosa", color="#1b7a3d", geojson=json.dumps(ESTE)))
    return zones


def test_los_puntos_quedan_adentro_y_separados():
    square = box(0, 0, 100, 100)
    points = spread_points(square, 4)
    assert len(points) == 4
    assert all(square.contains(Point(p)) for p in points)
    gaps = [Point(a).distance(Point(b)) for i, a in enumerate(points) for b in points[i + 1:]]
    assert min(gaps) > 30


def test_siempre_salen_los_mismos_puntos():
    assert spread_points(box(0, 0, 100, 60), 3) == spread_points(box(0, 0, 100, 60), 3)


def test_tres_puntos_por_zona_dentro_de_su_zona():
    points = sample_points(_zones(), buffer_m=0, per_zone=3)
    assert [p["name"] for p in points] == [
        "Débil 1", "Débil 2", "Débil 3", "Vigorosa 1", "Vigorosa 2", "Vigorosa 3",
    ]
    for p in points:
        zone = to_shape(OESTE if p["zone_id"] == "d" else ESTE)
        assert zone.contains(Point(p["lon"], p["lat"]))


def test_la_cabecera_deja_los_puntos_lejos_del_borde_del_lote():
    lot = to_shape(LOTE)
    for p in sample_points(_zones(), buffer_m=15, per_zone=5):
        # Unos 15 m en grados de latitud; la cabecera saca los puntos de esa franja.
        assert lot.exterior.distance(Point(p["lon"], p["lat"])) > 15 / 111_320 * 0.9


def test_sin_lote_avisa():
    with pytest.raises(ValueError, match="lote"):
        sample_points(_zones(with_lot=False), buffer_m=0, per_zone=3)


def test_sin_zonas_avisa():
    with pytest.raises(ValueError, match="zonas"):
        sample_points(_zones(with_classes=False), buffer_m=0, per_zone=3)


def test_kml_y_gpx_se_leen():
    points = sample_points(_zones(), buffer_m=0, per_zone=2)
    kml = ET.fromstring(to_kml("Lote <Norte> & Sur", points))
    ns = {"k": "http://www.opengis.net/kml/2.2"}
    assert len(kml.findall(".//k:Placemark", ns)) == 4
    lon, lat, _ = kml.find(".//k:coordinates", ns).text.split(",")
    assert (float(lon), float(lat)) == (points[0]["lon"], points[0]["lat"])
    gpx = ET.fromstring(to_gpx("Lote", points))
    wpts = gpx.findall("{http://www.topografix.com/GPX/1/1}wpt")
    assert [w.find("{http://www.topografix.com/GPX/1/1}name").text for w in wpts][:2] == ["Débil 1", "Débil 2"]


def test_las_manchitas_no_reciben_puntos():
    parche = box(0, 0, 40, 40)
    manchas = [box(100 + i * 3, 0, 100 + i * 3 + 0.5, 0.5) for i in range(200)]
    zona = unary_union([parche, *manchas])
    elegido = _patches(zona)
    assert elegido.equals(parche)
    # Sin parches caminables queda el más grande.
    assert _patches(unary_union([box(0, 0, 1, 1), box(5, 5, 7, 7)])).equals(box(5, 5, 7, 7))


def test_parches_chicos_en_puntas_de_un_lote_grande_no_llenan_la_memoria():
    """Dos parches de 6 x 6 m en puntas opuestas de 5 km: sin tope, la grilla de candidatos
    pedía unos 2.000 millones de puntos y el muestreo llenaba la memoria del servidor."""
    import time

    zona = unary_union([box(0, 0, 6, 6), box(4994, 4994, 5000, 5000)])
    inicio = time.monotonic()
    puntos = spread_points(zona, 3)
    assert time.monotonic() - inicio < 5
    assert len(set(puntos)) == 3
    assert all(zona.contains(Point(x, y)) for x, y in puntos)
