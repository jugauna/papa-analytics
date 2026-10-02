import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_project, require_editor
from app.core.config import settings
from app.core.db import get_db
from app.models import Field, Layer, Project, User, Zone
from app.schemas import CultivoFlight, CultivoOut, DesiccationOut, DoseLine
from app.services.cog import project_dir
from app.services.cultivo import (
    analysis_geometry,
    canopy_percent,
    desiccation,
    dose_total,
    field_label,
    vra_zip,
    write_difference,
)
from app.services.flight import as_utc
from app.services.layers import KIND_FILES, upsert_layer
from app.services.zonal import dumps

router = APIRouter(dependencies=[Depends(get_current_user)])


def clip_for(db: Session, project: Project) -> dict | None:
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    try:
        return analysis_geometry(zones, project.buffer_m or 0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def cultivo_payload(db: Session, project: Project) -> CultivoOut:
    field = db.get(Field, project.field_id) if project.field_id else None
    flights: list[Project] = []
    if project.field_id:
        flights = (
            db.query(Project)
            .filter(Project.field_id == project.field_id)
            .all()
        )
        flights.sort(key=lambda item: item.flight_started_at or item.created_at)
    zones = list(project.zones) if project.zones else db.query(Zone).filter(Zone.project_id == project.id).all()
    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    raw = {}
    if project.desiccation_json:
        try:
            raw = json.loads(project.desiccation_json)
        except json.JSONDecodeError:
            raw = {}
    return CultivoOut(
        buffer_m=project.buffer_m or 0,
        field_id=project.field_id or "",
        field_name=field.name if field else "",
        canopy_pct=project.canopy_pct,
        canopy_kind=project.canopy_kind or "",
        flights=[
            CultivoFlight(
                id=item.id,
                name=item.name,
                flight_started_at=as_utc(item.flight_started_at),
                canopy_pct=item.canopy_pct,
                canopy_kind=item.canopy_kind or "",
            )
            for item in flights
        ],
        desiccation=DesiccationOut(**raw) if raw else None,
        doses=[
            DoseLine(
                zone_id=zone.id,
                name=zone.name,
                area_ha=zone.area_ha,
                dose=zone.dose,
                total=(zone.dose or 0) * zone.area_ha,
            )
            for zone in classes
        ],
        dose_total=dose_total(zones),
    )


def assign_field(db: Session, project: Project, name: str) -> None:
    cleaned = (name or "").strip()
    if not cleaned:
        project.field_id = ""
        return
    field = db.query(Field).filter(Field.name == cleaned).one_or_none()
    if field is None:
        field = Field(name=cleaned)
        db.add(field)
        db.flush()
    project.field_id = field.id


def _layer(project: Project, kind: str) -> Layer | None:
    return next((layer for layer in project.layers if layer.kind == kind), None)


@router.get("/{project_id}/cultivo", response_model=CultivoOut)
def get_cultivo(project_id: str, db: Session = Depends(get_db)):
    project = get_project(db, project_id)
    return cultivo_payload(db, project)


@router.post("/{project_id}/canopy", response_model=CultivoOut)
def measure_canopy(
    project_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    kind = "ndvi" if _layer(project, "ndvi") else "vari" if _layer(project, "vari") else ""
    layer = _layer(project, kind) if kind else None
    if layer is None:
        raise HTTPException(status_code=400, detail="Generá NDVI o VARI primero")
    try:
        project.canopy_pct = canopy_percent(layer.cog_path, kind, clip_for(db, project))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    project.canopy_kind = kind
    db.add(project)
    db.commit()
    db.refresh(project)
    return cultivo_payload(db, project)


@router.post("/{project_id}/compare", response_model=CultivoOut)
def compare_flights(
    project_id: str,
    other_id: str = Query(...),
    kind: str = Query("ndvi"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    if kind not in {"ndvi", "ndre"}:
        raise HTTPException(status_code=400, detail="La diferencia es de NDVI o NDRE")
    project = get_project(db, project_id)
    other = get_project(db, other_id)
    if not project.field_id or project.field_id != other.field_id:
        raise HTTPException(status_code=400, detail="Los dos vuelos tienen que ser del mismo lote")
    newer_layer = _layer(project, kind)
    older_layer = _layer(other, kind)
    if newer_layer is None or older_layer is None:
        label = field_label(kind)
        raise HTTPException(status_code=400, detail=f"Los dos vuelos necesitan {label}")
    clip = clip_for(db, project)
    folder = project_dir(settings.data_dir, project.id)
    dst = folder / KIND_FILES["difference"]
    try:
        stats = write_difference(newer_layer.cog_path, older_layer.cog_path, dst, clip)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    upsert_layer(db, project.id, "difference", dst, dst.name)
    payload = {
        "other_id": other.id,
        "other_name": other.name,
        "kind": kind,
        "mean_diff": stats["mean"],
        "gain_pct": stats["gain_pct"],
        "loss_pct": stats["loss_pct"],
    }
    db.query(Zone).filter(Zone.project_id == project.id, Zone.role == "still_green").delete()
    if kind == "ndre":
        try:
            dry = desiccation(newer_layer.cog_path, older_layer.cog_path, clip)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        payload.update(
            {
                "ndre_drop": dry["ndre_drop"],
                "still_green_pct": dry["still_green_pct"],
                "still_green_ha": dry["still_green_ha"],
            }
        )
        geom = dry.get("still_green_geojson")
        if geom:
            area_m2 = (dry["still_green_ha"] or 0) * 10_000
            db.add(
                Zone(
                    project_id=project.id,
                    name="Sigue verde",
                    role="still_green",
                    class_key="sigue_verde",
                    color="#22c55e",
                    description=f"NDRE ≥ {0.2:.1f} respecto de {other.name}",
                    geojson=dumps(geom),
                    area_m2=area_m2,
                    area_ha=dry["still_green_ha"] or 0,
                )
            )
    project.desiccation_json = json.dumps(payload)
    db.add(project)
    db.commit()
    db.refresh(project)
    return cultivo_payload(db, project)


@router.get("/{project_id}/vra.zip")
def export_vra(
    project_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    try:
        payload = vra_zip(zones)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    filename = f"{project.name.replace(' ', '_')}_dosis.zip"
    return Response(
        payload,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
