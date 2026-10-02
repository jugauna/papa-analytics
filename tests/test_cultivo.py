"""TC-10: lote efectivo, dosis y curva del lote."""

import json

import pytest

from app.models import Zone
from app.services.cultivo import analysis_geometry, dose_total, index_mean, series_key
from app.services.zonal import area_from_geojson

# Cuadrado de unos 111 m de lado cerca de Balcarce.
LOTE = {
    "type": "Polygon",
    "coordinates": [[[-58.3, -37.8], [-58.299, -37.8], [-58.299, -37.799], [-58.3, -37.799], [-58.3, -37.8]]],
}
HUECO = {
    "type": "Polygon",
    "coordinates": [
        [[-58.2998, -37.7998], [-58.2995, -37.7998], [-58.2995, -37.7995], [-58.2998, -37.7995], [-58.2998, -37.7998]]
    ],
}


def _zone(role: str, geojson: dict, **kwargs) -> Zone:
    return Zone(role=role, geojson=json.dumps(geojson), **kwargs)


def _ha(geojson: dict) -> float:
    return area_from_geojson(geojson)[1]


def test_sin_lote_no_hay_recorte():
    assert analysis_geometry([_zone("annotation", LOTE)]) is None


def test_el_margen_achica_el_lote():
    full = _ha(analysis_geometry([_zone("boundary", LOTE)]))
    inner = _ha(analysis_geometry([_zone("boundary", LOTE)], buffer_m=10))
    assert inner < full
    # Quedan unos 91 x 89 m de los 111 x 88 m originales.
    assert 0.6 < inner / full < 0.85


def test_la_exclusion_se_resta_del_lote():
    full = _ha(analysis_geometry([_zone("boundary", LOTE)]))
    holed = _ha(analysis_geometry([_zone("boundary", LOTE), _zone("exclusion", HUECO)]))
    assert holed == pytest.approx(full - _ha(HUECO), rel=0.01)


def test_un_margen_que_se_come_el_lote_avisa():
    with pytest.raises(ValueError):
        analysis_geometry([_zone("boundary", LOTE)], buffer_m=80)


def test_la_dosis_total_suma_solo_las_zonas_de_clase():
    zones = [
        _zone("vari_class", LOTE, dose=100, area_ha=2.0),
        _zone("vari_class", LOTE, dose=50, area_ha=1.5),
        _zone("vari_class", LOTE, dose=None, area_ha=4.0),
        _zone("annotation", LOTE, dose=999, area_ha=1.0),
    ]
    assert dose_total(zones) == pytest.approx(275.0)


@pytest.fixture
def indice(tmp_path):
    """NDVI de 100 x 100 en WGS84 sobre LOTE: mitad oeste 0,2 y mitad este 0,8."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_bounds

    data = np.full((100, 100), 0.2, dtype="float32")
    data[:, 50:] = 0.8
    path = tmp_path / "ndvi_cog.tif"
    with rasterio.open(
        path, "w", driver="GTiff", width=100, height=100, count=1, dtype="float32",
        crs="EPSG:4326", transform=from_bounds(-58.3, -37.8, -58.299, -37.799, 100, 100),
    ) as dst:
        dst.write(data, 1)
    return path


def test_el_promedio_usa_todo_el_raster_sin_lote(indice):
    assert index_mean(indice, None) == pytest.approx(0.5, abs=0.01)


def test_el_promedio_respeta_el_lote(indice):
    este = {
        "type": "Polygon",
        "coordinates": [[[-58.2995, -37.8], [-58.299, -37.8], [-58.299, -37.799], [-58.2995, -37.799], [-58.2995, -37.8]]],
    }
    assert index_mean(indice, este) == pytest.approx(0.8, abs=0.01)


def test_la_huella_cambia_con_el_lote_y_con_el_indice():
    base = series_key("/data/p/ndvi_cog.tif", 1000, LOTE)
    assert base == series_key("/data/p/ndvi_cog.tif", 1000, LOTE)
    assert base != series_key("/data/p/ndvi_cog.tif", 1001, LOTE)
    assert base != series_key("/data/p/ndvi_cog.tif", 1000, HUECO)
    assert base != series_key("/data/p/ndvi_cog.tif", 1000, None)
