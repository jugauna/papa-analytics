import json

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_project, require_editor
from app.core.db import SessionLocal, get_db
from app.models import Layer, User, Zone
from app.schemas import TaskStartOut, ZoneCreate, ZoneOut, ZoneStatsOut, ZoneUpdate
from app.services.background import start_task
from app.services.zonal import area_from_geojson, as_geometry, dumps, feature_collection, parse_uploaded_geometry, stats_for_zone
from app.services.zoning import INDEX_KINDS, INDEX_LABELS, READINGS, auto_boundary, auto_index_zones, reading_zones
from app.services.cultivo import analysis_geometry

router = APIRouter(dependencies=[Depends(get_current_user)])

ROLES = {"annotation", "boundary", "vari_class", "exclusion", "still_green"}


def _zone_out(zone: Zone) -> ZoneOut:
    return ZoneOut(
        id=zone.id,
        project_id=zone.project_id,
        name=zone.name,
        role=zone.role or "annotation",
        class_key=zone.class_key or "",
        color=zone.color,
        description=zone.description,
        geojson=json.loads(zone.geojson),
        area_m2=zone.area_m2,
        area_ha=zone.area_ha,
        dose=zone.dose,
        created_at=zone.created_at,
    )


def _clear_boundary(db: Session, project_id: str, keep_id: str | None = None) -> None:
    q = db.query(Zone).filter(Zone.project_id == project_id, Zone.role == "boundary")
    if keep_id:
        q = q.filter(Zone.id != keep_id)
    for item in q.all():
        item.role = "annotation"


def _make_zone(project_id: str, payload: ZoneCreate) -> Zone:
    geom = as_geometry(payload.geojson)
    area_m2, area_ha = area_from_geojson(geom)
    role = payload.role if payload.role in ROLES else "annotation"
    name = payload.name.strip() or ("LOTE" if role == "boundary" else "ÁREA")
    return Zone(
        project_id=project_id,
        name=name,
        role=role,
        class_key=payload.class_key or "",
        color=payload.color or ("#ffffff" if role == "boundary" else "#f472b6"),
        description=payload.description,
        geojson=dumps(geom),
        area_m2=area_m2,
        area_ha=area_ha,
    )


@router.get("/{project_id}/zones", response_model=list[ZoneOut])
def list_zones(project_id: str, db: Session = Depends(get_db)):
    get_project(db, project_id)
    zones = db.query(Zone).filter(Zone.project_id == project_id).order_by(Zone.created_at.asc()).all()
    return [_zone_out(z) for z in zones]


@router.get("/{project_id}/zones/export")
def export_zones(project_id: str, db: Session = Depends(get_db)):
    get_project(db, project_id)
    zones = db.query(Zone).filter(Zone.project_id == project_id).order_by(Zone.created_at.asc()).all()
    return JSONResponse(feature_collection(zones))


@router.post("/{project_id}/zones", response_model=ZoneOut)
def create_zone(
    project_id: str,
    payload: ZoneCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    if payload.role == "boundary":
        _clear_boundary(db, project.id)
    zone = _make_zone(project.id, payload)
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return _zone_out(zone)


@router.post("/{project_id}/zones/import", response_model=ZoneOut)
async def import_boundary(
    project_id: str,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    raw = await file.read()
    try:
        geom = parse_uploaded_geometry(raw, file.filename or "")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"No se pudo leer el lote: {exc}") from exc
    _clear_boundary(db, project.id)
    zone = _make_zone(
        project.id,
        ZoneCreate(name="LOTE", role="boundary", color="#ffffff", geojson=geom),
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return _zone_out(zone)


def _analysis_clip(project, zones: list[Zone]) -> dict | None:
    try:
        return analysis_geometry(zones, project.buffer_m or 0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _index_layer(project, kind: str) -> Layer:
    if kind not in INDEX_KINDS:
        raise HTTPException(status_code=400, detail="Índice no soportado")
    layer = next((item for item in project.layers if item.kind == kind), None)
    if not layer:
        label = INDEX_LABELS[kind]
        raise HTTPException(status_code=400, detail=f"Generá {label} primero")
    return layer


def _zones_payload(zones: list[Zone]) -> list[dict]:
    return [_zone_out(zone).model_dump(mode="json") for zone in zones]


def _compute_index_zones(project_id: str, kind: str) -> list[dict]:
    db = SessionLocal()
    try:
        project = get_project(db, project_id)
        layer = _index_layer(project, kind)
        zones = db.query(Zone).filter(Zone.project_id == project.id).all()
        clip = _analysis_clip(project, zones)
        try:
            rows = auto_index_zones(layer.cog_path, kind, clip)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        created = _store_rows(db, project.id, rows, "vari_class")
        return _zones_payload(created)
    finally:
        db.close()


@router.post("/{project_id}/zones/auto-vari", response_model=TaskStartOut)
def generate_vari_zones(
    project_id: str,
    kind: str = Query("vari"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    _index_layer(project, kind)
    project_id = project.id
    index_kind = kind
    task = start_task(project_id, lambda: _compute_index_zones(project_id, index_kind))
    return TaskStartOut(id=task.id, status=task.status)


def _store_rows(db: Session, project_id: str, rows: list[dict], replace_role: str) -> list[Zone]:
    db.query(Zone).filter(Zone.project_id == project_id, Zone.role == replace_role).delete()
    created: list[Zone] = []
    for row in rows:
        zone = Zone(
            project_id=project_id,
            name=row["name"],
            role=row["role"],
            class_key=row["class_key"],
            color=row["color"],
            description=row["description"],
            geojson=dumps(row["geojson"]),
            area_m2=row["area_m2"],
            area_ha=row["area_ha"],
        )
        db.add(zone)
        created.append(zone)
    db.commit()
    for zone in created:
        db.refresh(zone)
    return created


def _compute_boundary(project_id: str, kind: str) -> dict:
    db = SessionLocal()
    try:
        project = get_project(db, project_id)
        layer = _index_layer(project, kind)
        try:
            row = auto_boundary(layer.cog_path, kind)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        _clear_boundary(db, project.id)
        zone = Zone(
            project_id=project.id,
            name=row["name"],
            role="boundary",
            class_key=row["class_key"],
            color=row["color"],
            description=row["description"],
            geojson=dumps(row["geojson"]),
            area_m2=row["area_m2"],
            area_ha=row["area_ha"],
        )
        db.add(zone)
        db.commit()
        db.refresh(zone)
        return _zone_out(zone).model_dump(mode="json")
    finally:
        db.close()


@router.post("/{project_id}/zones/auto-boundary", response_model=TaskStartOut)
def generate_boundary(
    project_id: str,
    kind: str = Query("vari"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    _index_layer(project, kind)
    project_id = project.id
    index_kind = kind
    task = start_task(project_id, lambda: _compute_boundary(project_id, index_kind))
    return TaskStartOut(id=task.id, status=task.status)


def _compute_reading(project_id: str, recipe: str) -> list[dict]:
    db = SessionLocal()
    try:
        project = get_project(db, project_id)
        vari = next((layer for layer in project.layers if layer.kind == "vari"), None)
        if not vari:
            raise HTTPException(status_code=400, detail="Generá VARI primero")
        zones = db.query(Zone).filter(Zone.project_id == project.id).all()
        clip = _analysis_clip(project, zones)
        try:
            rows = reading_zones(vari.cog_path, recipe, clip)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        created = _store_rows(db, project.id, rows, "vari_class")
        return _zones_payload(created)
    finally:
        db.close()


@router.post("/{project_id}/zones/readings/{recipe}", response_model=TaskStartOut)
def generate_reading(
    project_id: str,
    recipe: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    if recipe not in READINGS:
        raise HTTPException(status_code=400, detail="Lectura no soportada")
    if not any(layer.kind == "vari" for layer in project.layers):
        raise HTTPException(status_code=400, detail="Generá VARI primero")
    project_id = project.id
    task = start_task(project_id, lambda: _compute_reading(project_id, recipe))
    return TaskStartOut(id=task.id, status=task.status)


@router.post("/{project_id}/zones/{zone_id}/as-boundary", response_model=ZoneOut)
def set_as_boundary(
    project_id: str,
    zone_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    get_project(db, project_id)
    zone = db.get(Zone, zone_id)
    if not zone or zone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    _clear_boundary(db, project_id, keep_id=zone.id)
    zone.role = "boundary"
    if zone.name in {"ÁREA", "CÍRCULO", "Área"}:
        zone.name = "LOTE"
    if zone.color in {"#f472b6", "#F472B6"}:
        zone.color = "#ffffff"
    db.commit()
    db.refresh(zone)
    return _zone_out(zone)


@router.patch("/{project_id}/zones/{zone_id}", response_model=ZoneOut)
def update_zone(
    project_id: str,
    zone_id: str,
    payload: ZoneUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    get_project(db, project_id)
    zone = db.get(Zone, zone_id)
    if not zone or zone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    if payload.name is not None:
        zone.name = payload.name.strip() or zone.name
    if payload.role is not None and payload.role in ROLES:
        if payload.role == "boundary":
            _clear_boundary(db, project_id, keep_id=zone.id)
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
    return _zone_out(zone)


@router.delete("/{project_id}/zones/{zone_id}")
def delete_zone(
    project_id: str, zone_id: str, db: Session = Depends(get_db), _: User = Depends(require_editor)
):
    get_project(db, project_id)
    zone = db.get(Zone, zone_id)
    if not zone or zone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    db.delete(zone)
    db.commit()
    return {"ok": True}


@router.get("/{project_id}/zones/{zone_id}/stats", response_model=ZoneStatsOut)
def zone_stats(
    project_id: str,
    zone_id: str,
    kind: str = Query("vari"),
    db: Session = Depends(get_db),
):
    get_project(db, project_id)
    zone = db.get(Zone, zone_id)
    if not zone or zone.project_id != project_id:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    layer = (
        db.query(Layer)
        .filter(Layer.project_id == project_id, Layer.kind == kind)
        .one_or_none()
    )
    if not layer:
        raise HTTPException(status_code=404, detail=f"Capa {kind} no encontrada")
    stats = stats_for_zone(json.loads(zone.geojson), layer.cog_path)
    return ZoneStatsOut(zone_id=zone.id, layer_kind=kind, **stats)
