"""TC-04 y TC-08: una subida no frena al resto de la app."""

import inspect

import pytest

from app.api import deposito, odm, projects, zones


@pytest.mark.parametrize(
    "route",
    [projects.upload_raster, odm.create_job, deposito.upload_file, zones.import_boundary],
)
def test_las_subidas_corren_en_un_hilo_aparte(route):
    # Hay un solo proceso de Uvicorn. Una ruta async que copia o convierte el archivo traba
    # a todos; una ruta común FastAPI la corre en su pool de hilos.
    assert not inspect.iscoroutinefunction(route)
