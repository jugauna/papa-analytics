"""TC-04, TC-07 y TC-10: fechas en UTC, fecha de vuelo propia, nombres de descarga y canopia vencida."""

import json
from datetime import datetime, timedelta, timezone

from app.core.types import UTCDateTime
from app.models import Layer, Project, Zone
from app.services.downloads import attachment, download_name

LOTE = {
    "type": "Polygon",
    "coordinates": [[[-58.3, -37.8], [-58.299, -37.8], [-58.299, -37.799], [-58.3, -37.799], [-58.3, -37.8]]],
}


def test_la_fecha_vuelve_en_utc_con_zona():
    column = UTCDateTime()
    art = timezone(timedelta(hours=-3))
    stored = column.process_bind_param(datetime(2026, 9, 1, 9, 0, tzinfo=art), None)
    assert stored == datetime(2026, 9, 1, 12, 0)
    back = column.process_result_value(stored, None)
    assert back == datetime(2026, 9, 1, 12, 0, tzinfo=timezone.utc)
    assert back.tzinfo is not None


def test_un_proyecto_sin_fotos_no_toma_la_fecha_de_otro_vuelo(tmp_path, monkeypatch):
    from app.core.config import settings
    from app.services import flight

    monkeypatch.setattr(settings, "data_dir", tmp_path)
    vuelo = tmp_path / "incoming" / "2026-09-28-otro-lote"
    vuelo.mkdir(parents=True)
    for i in range(3):
        (vuelo / f"DJI_20260928101500_{i:04d}.JPG").write_bytes(b"jpg")

    class _NoJobs:
        def query(self, *_):
            return self

        def filter(self, *_):
            return self

        def order_by(self, *_):
            return self

        def all(self):
            return []

    assert flight.discover_image_folder(_NoJobs(), Project(id="sin-fotos")) is None


def test_el_nombre_de_descarga_no_rompe_el_encabezado():
    assert download_name('Lote "Norte" / 2', "pdf") == "Lote_Norte_2.pdf"
    assert download_name("", "zip", "_dosis") == "proyecto_dosis.zip"
    header = attachment("Lote_Norte_2.pdf")
    assert header.startswith('attachment; filename="Lote_Norte_2.pdf"')
    assert '"' not in header.split("filename*=")[1]


def _flight(buffer_m=0.0, canopy_key=None):
    """Vuelo con NDVI y su promedio al día para el lote sin margen."""
    from app.services.cultivo import series_key

    layer = Layer(kind="ndvi", cog_path="/data/p/ndvi_cog.tif", file_bytes=1000)
    project = Project(
        id="p",
        name="Vuelo",
        buffer_m=buffer_m,
        canopy_pct=55.0,
        canopy_kind="ndvi",
        layers=[layer],
        zones=[Zone(role="boundary", geojson=json.dumps(LOTE))],
    )
    key = series_key(layer.cog_path, layer.file_bytes, LOTE)
    cache = {"ndvi": {"key": key, "mean": 0.5}}
    if canopy_key:
        cache["canopy"] = {"key": key if canopy_key == "actual" else canopy_key}
    project.index_json = json.dumps(cache)
    return project


def test_la_canopia_vale_mientras_no_cambie_el_lote():
    from app.services.seguimiento import flight_point as _flight_point

    point, stale = _flight_point(_flight(canopy_key="actual"))
    assert point.canopy_pct == 55.0 and not stale


def test_la_canopia_vence_si_cambia_el_margen():
    from app.services.seguimiento import flight_point as _flight_point

    point, stale = _flight_point(_flight(buffer_m=10, canopy_key="actual"))
    assert point.canopy_pct is None and stale


def test_la_canopia_vieja_sin_huella_se_vuelve_a_medir():
    from app.services.seguimiento import flight_point as _flight_point

    point, stale = _flight_point(_flight())
    assert point.canopy_pct is None and stale
