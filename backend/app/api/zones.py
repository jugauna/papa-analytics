import json

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_project, require_editor
from app.core.db import get_db
from app.models import Layer, User, Zone
from app.schemas import TaskStartOut, ZoneCreate, ZoneOut, ZoneStatsOut, ZoneUpdate
from app.services.background import start_task
from app.services.zonal import area_from_geojson, as_geometry, dumps, feature_collection, parse_uploaded_geometry, stats_for_zone
from app.services.zonas import (
    ROLES,
    check_reading,
    clear_boundary,
    compute_boundary,
    compute_index_zones,
    compute_reading,
    index_layer,
    make_zone,
    project_zones,
    zone_out,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


def _zone(db: Session, project_id: str, zone_id: str) -> Zone:
    get_project(db, project_id)
    zone = db.get(Zone, zone_id)
    if not zone or zone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    return zone


@router.get("/{project_id}/zones", response_model=list[ZoneOut])
def list_zones(project_id: str, db: Session = Depends(get_db)):
    get_project(db, project_id)
    return [zone_out(z) for z in project_zones(db, project_id)]


@router.get("/{project_id}/zones/export")
def export_zones(project_id: str, db: Session = Depends(get_db)):
    get_project(db, project_id)
    return JSONResponse(feature_collection(project_zones(db, project_id)))


@router.post("/{project_id}/zones", response_model=ZoneOut)
def create_zone(
    project_id: str,
    payload: ZoneCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    if payload.role == "boundary":
        clear_boundary(db, project.id)
    zone = make_zone(project.id, payload)
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return zone_out(zone)


@router.post("/{project_id}/zones/import", response_model=ZoneOut)
def import_boundary(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    raw = file.file.read()
    try:
        geom = parse_uploaded_geometry(raw, file.filename or "")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el lote: {exc}") from exc
    clear_boundary(db, project.id)
    zone = make_zone(project.id, ZoneCreate(name="LOTE", role="boundary", color="#ffffff", geojson=geom))
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return zone_out(zone)


@router.post("/{project_id}/zones/auto-vari", response_model=TaskStartOut)
def generate_vari_zones(
    project_id: str,
    kind: str = Query("vari"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    index_layer(project, kind)
    project_id = project.id
    task = start_task(project_id, lambda: compute_index_zones(project_id, kind))
    return TaskStartOut(id=task.id, status=task.status)


@router.post("/{project_id}/zones/auto-boundary", response_model=TaskStartOut)
def generate_boundary(
    project_id: str,
    kind: str = Query("vari"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    index_layer(project, kind)
    project_id = project.id
    task = start_task(project_id, lambda: compute_boundary(project_id, kind))
    return TaskStartOut(id=task.id, status=task.status)


@router.post("/{project_id}/zones/readings/{recipe}", response_model=TaskStartOut)
def generate_reading(
    project_id: str,
    recipe: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    check_reading(project, recipe)
    project_id = project.id
    task = start_task(project_id, lambda: compute_reading(project_id, recipe))
    return TaskStartOut(id=task.id, status=task.status)


@router.post("/{project_id}/zones/{zone_id}/as-boundary", response_model=ZoneOut)
def set_as_boundary(
    project_id: str,
    zone_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    zone = _zone(db, project_id, zone_id)
    clear_boundary(db, project_id, keep_id=zone.id)
    zone.role = "boundary"
    if zone.name in {"ÁREA", "CÍRCULO", "Área"}:
        zone.name = "LOTE"
    if zone.color in {"#f472b6", "#F472B6"}:
        zone.color = "#ffffff"
    db.commit()
    db.refresh(zone)
    return zone_out(zone)


@router.patch("/{project_id}/zones/{zone_id}", response_model=ZoneOut)
def update_zone(
    project_id: str,
    zone_id: str,
    payload: ZoneUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    zone = _zone(db, project_id, zone_id)
    if payload.name is not None:
        zone.name = payload.name.strip() or zone.name
    if payload.role is not None and payload.role in ROLES:
        if payload.role == "boundary":
            clear_boundary(db, project_id, keep_id=zone.id)
        zone.role = payload.role
    if payload.class_key is not None:
        zone.class_key = payload.class_key
    if payload.color is not None:
        zone.color = payload.color
    if payload.description is not None:
        zone.description = payload.description
    if payload.dose is not None:
        zone.dose = payload.dose
    if payload.geojson is not None:
        geom = as_geometry(payload.geojson)
        zone.geojson = dumps(geom)
        zone.area_m2, zone.area_ha = area_from_geojson(geom)
    db.commit()
    db.refresh(zone)
    return zone_out(zone)


@router.delete("/{project_id}/zones/{zone_id}")
def delete_zone(
    project_id: str, zone_id: str, db: Session = Depends(get_db), _: User = Depends(require_editor)
):
    db.delete(_zone(db, project_id, zone_id))
    db.commit()
    return {"ok": True}


@router.get("/{project_id}/zones/{zone_id}/stats", response_model=ZoneStatsOut)
def zone_stats(
    project_id: str,
    zone_id: str,
    kind: str = Query("vari"),
    db: Session = Depends(get_db),
):
    zone = _zone(db, project_id, zone_id)
    layer = (
        db.query(Layer)
        .filter(Layer.project_id == project_id, Layer.kind == kind)
        .one_or_none()
    )
    if not layer:
        raise HTTPException(status_code=404, detail=f"Capa {kind} no encontrada")
    stats = stats_for_zone(json.loads(zone.geojson), layer.cog_path)
    return ZoneStatsOut(zone_id=zone.id, layer_kind=kind, **stats)
