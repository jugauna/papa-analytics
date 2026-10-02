"""TC-07 y TC-10: costo de la dosis, Shapefile con costo e informe con la página de cultivo."""

import io
import json
import zipfile
from datetime import datetime, timezone

import pytest
import shapefile

from app.models import Zone
from app.services.cultivo import dose_cost, vra_zip
from app.services.pdf import CultivoReport, build_report, curve_png

ZONA = {
    "type": "Polygon",
    "coordinates": [[[-58.3, -37.8], [-58.299, -37.8], [-58.299, -37.799], [-58.3, -37.799], [-58.3, -37.8]]],
}


def _classes():
    return [
        Zone(name="Débil", role="vari_class", geojson=json.dumps(ZONA), area_ha=2.0, dose=100),
        Zone(name="Vigorosa", role="vari_class", geojson=json.dumps(ZONA), area_ha=3.0, dose=50),
        Zone(name="LOTE", role="boundary", geojson=json.dumps(ZONA), area_ha=5.5, dose=None),
    ]


def test_el_costo_es_dosis_por_hectarea_por_precio():
    total, per_ha = dose_cost(_classes(), price=10.0)
    # (100 x 2 + 50 x 3) kg x $10
    assert total == pytest.approx(3500.0)
    assert per_ha == pytest.approx(700.0)


def test_sin_precio_no_hay_costo():
    assert dose_cost(_classes(), price=None) == (None, None)


def test_el_shapefile_lleva_el_costo():
    pack = zipfile.ZipFile(io.BytesIO(vra_zip(_classes(), price=10.0)))
    reader = shapefile.Reader(
        shp=io.BytesIO(pack.read("dosis.shp")),
        shx=io.BytesIO(pack.read("dosis.shx")),
        dbf=io.BytesIO(pack.read("dosis.dbf")),
    )
    assert [f[0] for f in reader.fields[1:]] == ["NOMBRE", "HA", "DOSIS", "TOTAL", "COSTO"]
    assert [round(r["COSTO"]) for r in reader.records()] == [2000, 1500]


def test_la_curva_necesita_dos_fechas():
    one = [{"flight_started_at": datetime(2026, 9, 1, tzinfo=timezone.utc), "canopy_pct": 20}]
    assert curve_png(one) is None
    two = one + [{"flight_started_at": datetime(2026, 9, 20, tzinfo=timezone.utc), "canopy_pct": 60}]
    assert curve_png(two).getvalue()[:8] == b"\x89PNG\r\n\x1a\n"


def _pages(path) -> int:
    return path.read_bytes().count(b"/Type /Page\n") or path.read_bytes().count(b"/Type /Page")


def test_el_informe_suma_cultivo_y_puntos(tmp_path):
    base = dict(
        project_name="Lote Norte", notes="", total_ha=5.0, zones=[], rgb_image=None, vari_image=None,
        rgb_preview=None, vari_preview=None, vari_cog=None,
    )
    plain = build_report(tmp_path / "a.pdf", **base)
    crop = CultivoReport(
        dose_rows=[{"name": "Débil", "area_ha": 2.0, "dose": 100, "total": 200, "cost": 2000}],
        product="Urea", unit="kg", price=10, dose_total=200, cost=2000, cost_ha=1000,
        curve=curve_png([
            {"flight_started_at": datetime(2026, 9, 1, tzinfo=timezone.utc), "ndvi_mean": 0.3},
            {"flight_started_at": datetime(2026, 9, 20, tzinfo=timezone.utc), "ndvi_mean": 0.6},
        ]),
        samples=[
            {"name": f"Débil {i}", "zone": "Débil", "lat": -37.8, "lon": -58.3} for i in range(1, 31)
        ],
    )
    full = build_report(tmp_path / "b.pdf", **base, cultivo=crop)
    # Una página de cultivo y dos de puntos (28 por página).
    assert _pages(full) == _pages(plain) + 3
