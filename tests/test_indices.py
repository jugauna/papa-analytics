"""TC-05 y TC-06: índices desde el RGB, zonas por índice y lote automático."""

import numpy as np
import pytest
import rasterio
from rasterio.transform import from_bounds
from shapely.geometry import box, shape

from app.services.indices import compute_index, histogram
from app.services.zoning import auto_boundary, auto_index_zones

BOUNDS = (-58.3, -37.8, -58.299, -37.799)


@pytest.fixture
def rgb(tmp_path):
    """Mitad oeste suelo marrón, mitad este papa verde; un cuadrado más verde en el centro-este."""
    h, w = 120, 120
    r = np.full((h, w), 140, np.uint8)
    g = np.full((h, w), 110, np.uint8)
    b = np.full((h, w), 80, np.uint8)
    r[:, 60:], g[:, 60:], b[:, 60:] = 70, 140, 50
    r[40:80, 80:110], g[40:80, 80:110], b[40:80, 80:110] = 40, 170, 30
    path = tmp_path / "orthomosaic_cog.tif"
    with rasterio.open(
        path, "w", driver="GTiff", width=w, height=h, count=3, dtype="uint8",
        crs="EPSG:4326", transform=from_bounds(*BOUNDS, w, h),
    ) as dst:
        dst.write(np.stack([r, g, b]))
    return path


@pytest.fixture
def vari(rgb, tmp_path):
    return compute_index(rgb, tmp_path / "vari_cog.tif", "vari")


def test_el_vari_separa_suelo_y_papa(vari):
    with rasterio.open(vari) as src:
        data = src.read(1)
    assert data[:, :60].mean() < 0.02 < data[:, 60:].mean()
    assert data[50, 90] > data[10, 70]  # el cuadrado más verde da más


def test_el_histograma_ve_las_dos_mitades(vari):
    stats = histogram(vari, bins=16)
    assert len(stats["counts"]) == 16
    assert stats["min"] < 0 < stats["max"]


def test_las_zonas_ponen_suelo_al_oeste_y_vegetacion_al_este(vari):
    zones = {zone["class_key"]: zone for zone in auto_index_zones(vari, "vari")}
    assert "suelo" in zones and "vigorosa" in zones
    oeste = box(BOUNDS[0], BOUNDS[1], (BOUNDS[0] + BOUNDS[2]) / 2, BOUNDS[3])
    suelo = shape(zones["suelo"]["geojson"])
    assert suelo.intersection(oeste).area / suelo.area > 0.9
    total = sum(zone["area_ha"] for zone in zones.values())
    assert zones["suelo"]["area_ha"] == pytest.approx(total / 2, rel=0.1)


def test_un_indice_desconocido_avisa(rgb, tmp_path):
    with pytest.raises(ValueError):
        compute_index(rgb, tmp_path / "x.tif", "evi")


def test_el_lote_automatico_cubre_la_vegetacion(vari):
    lote = shape(auto_boundary(vari, "vari")["geojson"])
    este = box((BOUNDS[0] + BOUNDS[2]) / 2, BOUNDS[1], BOUNDS[2], BOUNDS[3])
    assert lote.intersection(este).area / este.area > 0.8
    assert lote.intersection(este).area / lote.area > 0.8
