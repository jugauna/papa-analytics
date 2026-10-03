from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_project, require_editor
from app.core.db import get_db
from app.models import Project, User, Zone
from app.schemas import CultivoOut, SamplePointOut, TaskStartOut
from app.services.background import start_task
from app.services.cultivo import vra_zip
from app.services.downloads import attachment, download_name
from app.services.muestreo import sample_points, to_gpx, to_kml
from app.services.seguimiento import (
    check_series,
    compare_layers,
    cultivo_payload,
    measure_project_canopy,
    refresh_series,
    run_compare,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


@router.get("/{project_id}/cultivo", response_model=CultivoOut)
def get_cultivo(project_id: str, db: Session = Depends(get_db)):
    return cultivo_payload(db, get_project(db, project_id))


@router.post("/{project_id}/canopy", response_model=CultivoOut)
def measure_canopy(
    project_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    return measure_project_canopy(db, get_project(db, project_id))


@router.post("/{project_id}/series", response_model=TaskStartOut)
def update_series(
    project_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    check_series(project)
    project_id = project.id
    task = start_task(project_id, lambda: refresh_series(project_id))
    return TaskStartOut(id=task.id, status=task.status)


@router.post("/{project_id}/compare", response_model=TaskStartOut)
def compare_flights(
    project_id: str,
    other_id: str = Query(...),
    kind: str = Query("ndvi"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    # La desecación con NDRE tarda decenas de segundos en un mosaico grande: corre aparte.
    project, other, _, _ = compare_layers(db, project_id, other_id, kind)
    ids = (project.id, other.id)
    task = start_task(ids[0], lambda: run_compare(ids[0], ids[1], kind))
    return TaskStartOut(id=task.id, status=task.status)


@router.get("/{project_id}/vra.zip")
def export_vra(
    project_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    return Response(
        vra_zip(zones, project.dose_price),
        media_type="application/zip",
        headers={"Content-Disposition": attachment(download_name(project.name, "zip", "_dosis"))},
    )


def _points(db: Session, project: Project, per_zone: int) -> list[dict]:
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    return sample_points(zones, project.buffer_m or 0, per_zone)


@router.get("/{project_id}/muestreo", response_model=list[SamplePointOut])
def get_sampling(
    project_id: str,
    por_zona: int = Query(3, ge=1, le=10),
    db: Session = Depends(get_db),
):
    return _points(db, get_project(db, project_id), por_zona)


@router.get("/{project_id}/muestreo.{fmt}")
def download_sampling(
    project_id: str,
    fmt: str,
    por_zona: int = Query(3, ge=1, le=10),
    db: Session = Depends(get_db),
):
    writers = {
        "kml": (to_kml, "application/vnd.google-earth.kml+xml"),
        "gpx": (to_gpx, "application/gpx+xml"),
    }
    if fmt not in writers:
        raise HTTPException(status_code=404, detail="Formato: kml o gpx")
    project = get_project(db, project_id)
    writer, media = writers[fmt]
    body = writer(f"{project.name} · muestreo", _points(db, project, por_zona))
    return Response(
        body,
        media_type=media,
        headers={"Content-Disposition": attachment(download_name(project.name, fmt, "_muestreo"))},
    )
