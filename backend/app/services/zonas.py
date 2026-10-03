"""Zonas del proyecto: alta, lote único y los cálculos que las generan en segundo plano."""

from __future__ import annotations

import json

from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.errors import UserError
from app.models import Layer, Project, Zone
from app.schemas import ZoneCreate, ZoneOut
from app.services.cultivo import analysis_geometry
from app.services.store import load_project
from app.services.zonal import area_from_geojson, as_geometry, dumps
from app.services.zoning import INDEX_KINDS, INDEX_LABELS, READINGS, auto_boundary, auto_index_zones, reading_zones

ROLES = {"annotation", "boundary", "vari_class", "exclusion", "still_green"}


def zone_out(zone: Zone) -> ZoneOut:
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


def zones_payload(zones: list[Zone]) -> list[dict]:
    return [zone_out(zone).model_dump(mode="json") for zone in zones]


def project_zones(db: Session, project_id: str) -> list[Zone]:
    return db.query(Zone).filter(Zone.project_id == project_id).order_by(Zone.created_at.asc()).all()


def clear_boundary(db: Session, project_id: str, keep_id: str | None = None) -> None:
    """Un solo lote por proyecto: el anterior pasa a ser un área común."""
    q = db.query(Zone).filter(Zone.project_id == project_id, Zone.role == "boundary")
    if keep_id:
        q = q.filter(Zone.id != keep_id)
    for item in q.all():
        item.role = "annotation"


def make_zone(project_id: str, payload: ZoneCreate) -> Zone:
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


def index_layer(project: Project, kind: str) -> Layer:
    if kind not in INDEX_KINDS:
        raise UserError("Índice no soportado")
    layer = next((item for item in project.layers if item.kind == kind), None)
    if not layer:
        raise UserError(f"Generá {INDEX_LABELS[kind]} primero")
    return layer


def check_reading(project: Project, recipe: str) -> None:
    if recipe not in READINGS:
        raise UserError("Lectura no soportada")
    if not any(layer.kind == "vari" for layer in project.layers):
        raise UserError("Generá VARI primero")


def _row_zone(project_id: str, row: dict, role: str | None = None) -> Zone:
    return Zone(
        project_id=project_id,
        name=row["name"],
        role=role or row["role"],
        class_key=row["class_key"],
        color=row["color"],
        description=row["description"],
        geojson=dumps(row["geojson"]),
        area_m2=row["area_m2"],
        area_ha=row["area_ha"],
    )


def store_rows(db: Session, project_id: str, rows: list[dict], replace_role: str) -> list[Zone]:
    db.query(Zone).filter(Zone.project_id == project_id, Zone.role == replace_role).delete()
    created = [_row_zone(project_id, row) for row in rows]
    db.add_all(created)
    db.commit()
    for zone in created:
        db.refresh(zone)
    return created


def _clip(db: Session, project: Project) -> dict | None:
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    return analysis_geometry(zones, project.buffer_m or 0)


def compute_index_zones(project_id: str, kind: str) -> list[dict]:
    db = SessionLocal()
    try:
        project = load_project(db, project_id)
        layer = index_layer(project, kind)
        rows = auto_index_zones(layer.cog_path, kind, _clip(db, project))
        return zones_payload(store_rows(db, project.id, rows, "vari_class"))
    finally:
        db.close()


def compute_boundary(project_id: str, kind: str) -> dict:
    db = SessionLocal()
    try:
        project = load_project(db, project_id)
        layer = index_layer(project, kind)
        row = auto_boundary(layer.cog_path, kind)
        clear_boundary(db, project.id)
        zone = _row_zone(project.id, row, role="boundary")
        db.add(zone)
        db.commit()
        db.refresh(zone)
        return zone_out(zone).model_dump(mode="json")
    finally:
        db.close()


def compute_reading(project_id: str, recipe: str) -> list[dict]:
    db = SessionLocal()
    try:
        project = load_project(db, project_id)
        check_reading(project, recipe)
        vari = index_layer(project, "vari")
        rows = reading_zones(vari.cog_path, recipe, _clip(db, project))
        return zones_payload(store_rows(db, project.id, rows, "vari_class"))
    finally:
        db.close()
