"""Arma el informe PDF de un proyecto: elige el índice, junta las vistas previas y la página de cultivo."""

from __future__ import annotations

import re
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Layer, Project, Zone
from app.schemas import ReportRequest
from app.services.cog import titiler_file_url
from app.services.cultivo import analysis_geometry
from app.services.flight import duration_seconds, ensure_project_context, format_art, format_duration, weather_dict
from app.services.layers import extra_qs
from app.services.muestreo import sample_points
from app.services.pdf import (
    CultivoReport,
    build_layer_pages,
    build_report,
    curve_png,
    decode_image,
    fetch_preview,
    weather_line,
)
from app.services.seguimiento import cultivo_payload
from app.services.weather import normalize_sky
from app.services.zoning import INDEX_LABELS


def kind_in_text(text: str) -> str:
    for kind, label in INDEX_LABELS.items():
        if re.search(rf"\b{re.escape(label)}\b", text or ""):
            return kind
    return ""


def pick_index(project: Project, zones: list[Zone], requested: str) -> tuple[Layer | None, str]:
    """El índice de las zonas guardadas manda; si no hay, el pedido; si no, el mejor disponible."""
    by_kind = {layer.kind: layer for layer in project.layers}
    counts: dict[str, int] = {}
    for zone in zones:
        if (zone.role or "") != "vari_class":
            continue
        kind = kind_in_text(zone.description or "")
        if kind:
            counts[kind] = counts.get(kind, 0) + 1
    zone_kind = max(counts, key=counts.get) if counts else ""
    if zone_kind and zone_kind in by_kind:
        return by_kind[zone_kind], zone_kind
    wanted = (requested or "").lower()
    if wanted in INDEX_LABELS and wanted in by_kind:
        return by_kind[wanted], wanted
    for kind in ("ndvi", "ndre", "vari", "tgi"):
        if kind in by_kind:
            return by_kind[kind], kind
    return None, ""


def zone_tipo(zone: Zone, index_kind: str) -> str:
    role = zone.role or "annotation"
    if role == "boundary":
        return "Lote"
    if role != "vari_class":
        return "Área"
    kind = kind_in_text(zone.description or "") or index_kind
    label = INDEX_LABELS.get(kind, "")
    return f"Zona {label}" if label else "Zona"


def cultivo_report(db: Session, project: Project, zones: list[Zone], samples_per_zone: int) -> CultivoReport:
    crop = cultivo_payload(db, project)
    report = CultivoReport(
        product=crop.dose_product,
        unit=crop.dose_unit,
        price=crop.dose_price,
        dose_total=crop.dose_total,
        cost=crop.dose_cost,
        cost_ha=crop.dose_cost_ha,
    )
    # La tabla de dosis va solo si alguna zona tiene dosis cargada.
    if any(line.dose for line in crop.doses):
        report.dose_rows = [line.model_dump() for line in crop.doses]
    report.curve = curve_png([flight.model_dump() for flight in crop.flights])
    if samples_per_zone:
        try:
            report.samples = sample_points(zones, project.buffer_m or 0, samples_per_zone)
        except ValueError:
            report.samples = []
    return report


def save_report_inputs(db: Session, project: Project, payload: ReportRequest) -> None:
    """Las notas y el cielo del informe quedan en el proyecto. Solo para quien puede editar."""
    if payload.weather_sky is not None:
        project.weather_sky = normalize_sky(payload.weather_sky)
    if payload.notes:
        project.notes = payload.notes
    db.add(project)
    db.commit()
    db.refresh(project)


REPORT_NAME = re.compile(r"^[0-9a-f-]{36}-[0-9a-f]{12}\.pdf$")


def run_report(project_id: str, payload: ReportRequest) -> dict:
    """Corre en segundo plano: un informe con muchas capas pasa los 100 s de Cloudflare."""
    from app.core.db import SessionLocal
    from app.services.downloads import download_name
    from app.services.store import load_project

    db = SessionLocal()
    try:
        project = load_project(db, project_id)
        dest = write_report(db, project, payload)
        return {"file": dest.name, "filename": download_name(project.name, "pdf")}
    finally:
        db.close()


def report_path(project_id: str, name: str) -> Path | None:
    """El PDF ya armado, solo si es de ese proyecto y tiene el nombre que le dimos."""
    if not REPORT_NAME.match(name) or not name.startswith(f"{project_id}-"):
        return None
    path = settings.reports_dir / name
    return path if path.is_file() else None


def write_report(db: Session, project: Project, payload: ReportRequest) -> Path:
    project = ensure_project_context(db, project)
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    index_layer, index_kind = pick_index(project, zones, payload.index_kind)
    rgb = next((layer for layer in project.layers if layer.kind == "orthomosaic"), None)
    dsm = next((layer for layer in project.layers if layer.kind == "dsm"), None)
    boundary = next((z for z in zones if z.role == "boundary"), None)
    clip = analysis_geometry(zones, project.buffer_m or 0) if boundary else None

    zone_rows = [
        {
            "name": zone.name,
            "role": zone.role or "annotation",
            "tipo": zone_tipo(zone, index_kind),
            "area_ha": zone.area_ha,
            "area_m2": zone.area_m2,
            "color": zone.color,
            "stats": {},
        }
        for zone in zones
    ]

    def preview(layer, extra: str):
        return fetch_preview(
            settings.titiler_internal_url,
            titiler_file_url(settings.backend_public_url, project.id, Path(layer.cog_path).name),
            extra,
        )

    rgb_preview = preview(rgb, extra_qs(rgb)) if payload.include_rgb and rgb else None
    same_index = (payload.index_kind or "").lower() == index_kind
    index_extra = extra_qs(index_layer) if index_layer else ""
    if index_layer and same_index and payload.vari_min is not None and payload.vari_max is not None:
        index_extra = f"rescale={payload.vari_min},{payload.vari_max}&colormap_name={payload.colormap or 'rdylgn'}"
    vari_preview = preview(index_layer, index_extra) if payload.include_vari and index_layer else None
    dsm_preview = preview(dsm, extra_qs(dsm)) if payload.include_dsm and dsm else None

    class_zones = [z for z in zones if z.role == "vari_class"]
    total_ha = (
        boundary.area_ha
        if boundary
        else sum(z.area_ha for z in class_zones)
        if class_zones
        else sum(z.area_ha for z in zones)
    )
    pages = build_layer_pages(
        rgb=rgb,
        vari=index_layer,
        dsm=dsm,
        index_kind=index_kind,
        include_rgb=payload.include_rgb,
        include_vari=payload.include_vari,
        include_dsm=payload.include_dsm,
        rgb_preview=rgb_preview,
        vari_preview=vari_preview,
        dsm_preview=dsm_preview,
        zone_ha=total_ha,
        vari_min=payload.vari_min if same_index else None,
        vari_max=payload.vari_max if same_index else None,
        clip=clip,
        class_zones=class_zones,
    )
    # Nombre único: dos informes del mismo proyecto a la vez no se pisan.
    dest = settings.reports_dir / f"{project.id}-{uuid.uuid4().hex[:12]}.pdf"
    build_report(
        dest,
        project_name=project.name,
        notes=payload.notes,
        total_ha=total_ha,
        zones=zone_rows,
        rgb_image=payload.rgb_image,
        vari_image=payload.vari_image,
        rgb_preview=rgb_preview,
        vari_preview=vari_preview,
        vari_cog=index_layer.cog_path if index_layer else None,
        acquired=format_art(project.flight_started_at),
        duration=format_duration(duration_seconds(project)),
        weather_line=weather_line(weather_dict(project), project.weather_sky),
        layers=pages,
        zone_image=decode_image(payload.rgb_image or payload.vari_image),
        index_kind=index_kind,
        cultivo=cultivo_report(db, project, zones, payload.samples_per_zone),
    )
    return dest
