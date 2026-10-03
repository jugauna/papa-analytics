"""Seguimiento del lote: curva entre vuelos, canopia, comparación, dosis y su costo.

La API solo arma la respuesta; acá viven las reglas. Los cálculos que tardan (`refresh_series`
y `run_compare`) abren su propia sesión porque corren en segundo plano.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.errors import UserError
from app.models import Field, Layer, Project, Zone
from app.schemas import CultivoFlight, CultivoOut, DesiccationOut, DoseLine
from app.services.cog import project_dir
from app.services.cultivo import (
    DOSE_UNITS,
    analysis_geometry,
    canopy_percent,
    desiccation,
    dose_cost,
    dose_total,
    field_label,
    index_mean,
    series_key,
    write_difference,
)
from app.services.flight import as_utc
from app.services.layers import KIND_FILES, upsert_layer
from app.services.store import load_project
from app.services.zonal import dumps

SERIES_KINDS = ("ndvi", "vari")
STILL_GREEN_LABEL = 0.2


class IndexMean(BaseModel):
    key: str
    mean: float | None = None


class CanopyStamp(BaseModel):
    key: str | None = None


class IndexCache(BaseModel):
    """Lo que guarda `projects.index_json`: el promedio de cada índice y la huella de la canopia."""

    model_config = ConfigDict(extra="ignore")

    ndvi: IndexMean | None = None
    vari: IndexMean | None = None
    canopy: CanopyStamp | None = None

    def mean_for(self, kind: str) -> IndexMean | None:
        return getattr(self, kind, None)


def read_cache(project: Project) -> IndexCache:
    try:
        return IndexCache.model_validate_json(project.index_json or "{}")
    except ValidationError:
        return IndexCache()


def write_cache(project: Project, cache: IndexCache) -> None:
    project.index_json = cache.model_dump_json(exclude_none=True)


def read_desiccation(project: Project) -> DesiccationOut | None:
    if not project.desiccation_json:
        return None
    try:
        return DesiccationOut.model_validate_json(project.desiccation_json)
    except ValidationError:
        return None


def layer_of(project: Project, kind: str) -> Layer | None:
    return next((layer for layer in project.layers if layer.kind == kind), None)


def clip_for(db: Session, project: Project) -> dict | None:
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    return analysis_geometry(zones, project.buffer_m or 0)


def flight_clip(flight: Project) -> tuple[dict | None, bool]:
    """Lote efectivo del vuelo. False si el margen o las exclusiones lo dejan vacío."""
    try:
        return analysis_geometry(list(flight.zones), flight.buffer_m or 0), True
    except ValueError:
        return None, False


def _layer_key(flight: Project, kind: str, clip: dict | None) -> str | None:
    layer = layer_of(flight, kind) if kind else None
    return series_key(layer.cog_path, layer.file_bytes or 0, clip) if layer else None


def canopy_fresh(flight: Project, cache: IndexCache, clip: dict | None, ok: bool) -> bool:
    """La canopia vale mientras no cambien el índice, el lote, el margen ni las exclusiones."""
    if flight.canopy_pct is None or not ok or cache.canopy is None or cache.canopy.key is None:
        return False
    return cache.canopy.key == _layer_key(flight, flight.canopy_kind or "", clip)


def measure_canopy(flight: Project, clip: dict | None, cache: IndexCache) -> None:
    kind = "ndvi" if layer_of(flight, "ndvi") else "vari" if layer_of(flight, "vari") else ""
    if not kind:
        raise UserError("Generá NDVI o VARI primero")
    flight.canopy_pct = canopy_percent(layer_of(flight, kind).cog_path, kind, clip)
    flight.canopy_kind = kind
    cache.canopy = CanopyStamp(key=_layer_key(flight, kind, clip))
    write_cache(flight, cache)


def flight_point(flight: Project) -> tuple[CultivoFlight, bool]:
    """El punto de la curva y si le falta recalcular algo."""
    clip, ok = flight_clip(flight)
    cache = read_cache(flight)
    means: dict[str, float | None] = {}
    stale = False
    for kind in SERIES_KINDS:
        layer = layer_of(flight, kind)
        entry = cache.mean_for(kind)
        if layer is None or not ok:
            means[kind] = None
            continue
        if entry and entry.key == series_key(layer.cog_path, layer.file_bytes or 0, clip):
            means[kind] = entry.mean
        else:
            means[kind] = None
            stale = True
    fresh = canopy_fresh(flight, cache, clip, ok)
    if flight.canopy_pct is not None and not fresh:
        stale = True
    point = CultivoFlight(
        id=flight.id,
        name=flight.name,
        flight_started_at=as_utc(flight.flight_started_at),
        canopy_pct=flight.canopy_pct if fresh else None,
        canopy_kind=flight.canopy_kind or "",
        ndvi_mean=means["ndvi"],
        vari_mean=means["vari"],
        has_lot=clip is not None,
    )
    return point, stale


def field_flights(db: Session, project: Project) -> list[Project]:
    if not project.field_id:
        return []
    flights = db.query(Project).filter(Project.field_id == project.field_id).all()
    flights.sort(key=lambda item: as_utc(item.flight_started_at) or as_utc(item.created_at))
    return flights


def cultivo_payload(db: Session, project: Project) -> CultivoOut:
    field = db.get(Field, project.field_id) if project.field_id else None
    points = [flight_point(item) for item in field_flights(db, project)]
    zones = list(project.zones) if project.zones else db.query(Zone).filter(Zone.project_id == project.id).all()
    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    price = project.dose_price
    cost, cost_ha = dose_cost(zones, price)
    clip, ok = flight_clip(project)
    return CultivoOut(
        buffer_m=project.buffer_m or 0,
        field_id=project.field_id or "",
        field_name=field.name if field else "",
        canopy_pct=project.canopy_pct,
        canopy_kind=project.canopy_kind or "",
        canopy_stale=project.canopy_pct is not None and not canopy_fresh(project, read_cache(project), clip, ok),
        flights=[point for point, _ in points],
        series_stale=any(stale for _, stale in points),
        has_lot=any((zone.role or "") == "boundary" for zone in zones),
        desiccation=read_desiccation(project),
        doses=[
            DoseLine(
                zone_id=zone.id,
                name=zone.name,
                area_ha=zone.area_ha,
                dose=zone.dose,
                total=(zone.dose or 0) * zone.area_ha,
                cost=(zone.dose or 0) * zone.area_ha * price if price is not None else None,
            )
            for zone in classes
        ],
        dose_total=dose_total(zones),
        dose_product=project.dose_product or "",
        dose_unit=project.dose_unit or "kg",
        dose_price=price,
        dose_cost=cost,
        dose_cost_ha=cost_ha,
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


def apply_dose_product(
    project: Project, product: str | None, unit: str | None, price: float | None, fields: set[str]
) -> None:
    if "dose_product" in fields:
        project.dose_product = (product or "").strip()[:80]
    if "dose_unit" in fields:
        if unit not in DOSE_UNITS:
            raise UserError("La unidad es kg o L")
        project.dose_unit = unit
    if "dose_price" in fields:
        # Sin precio vuelve a None: el panel deja de mostrar el costo.
        project.dose_price = price


def measure_project_canopy(db: Session, project: Project) -> CultivoOut:
    measure_canopy(project, clip_for(db, project), read_cache(project))
    db.add(project)
    db.commit()
    db.refresh(project)
    return cultivo_payload(db, project)


def check_series(project: Project) -> None:
    if not project.field_id:
        raise UserError("Poné un nombre de lote para armar la curva")


def refresh_series(project_id: str) -> dict:
    """Completa el promedio de NDVI y VARI, y la canopia vencida, en cada vuelo del lote."""
    db = SessionLocal()
    try:
        project = load_project(db, project_id)
        for flight in field_flights(db, project):
            clip, ok = flight_clip(flight)
            if not ok:
                continue
            cache = read_cache(flight)
            for kind in SERIES_KINDS:
                layer = layer_of(flight, kind)
                if layer is None:
                    setattr(cache, kind, None)
                    continue
                key = series_key(layer.cog_path, layer.file_bytes or 0, clip)
                entry = cache.mean_for(kind)
                if entry and entry.key == key:
                    continue
                try:
                    mean = index_mean(layer.cog_path, clip)
                except (ValueError, OSError):
                    # El lote no pisa el raster: queda sin punto y no se vuelve a intentar.
                    mean = None
                setattr(cache, kind, IndexMean(key=key, mean=mean))
            write_cache(flight, cache)
            if not canopy_fresh(flight, cache, clip, ok) and any(layer_of(flight, k) for k in SERIES_KINDS):
                try:
                    measure_canopy(flight, clip, cache)
                except (ValueError, OSError):
                    pass
            db.commit()
        db.refresh(project)
        return cultivo_payload(db, project).model_dump(mode="json")
    finally:
        db.close()


def compare_layers(db: Session, project_id: str, other_id: str, kind: str):
    if kind not in {"ndvi", "ndre"}:
        raise UserError("La diferencia es de NDVI o NDRE")
    project = load_project(db, project_id)
    other = load_project(db, other_id)
    if not project.field_id or project.field_id != other.field_id:
        raise UserError("Los dos vuelos tienen que ser del mismo lote")
    newer_layer = layer_of(project, kind)
    older_layer = layer_of(other, kind)
    if newer_layer is None or older_layer is None:
        raise UserError(f"Los dos vuelos necesitan {field_label(kind)}")
    return project, other, newer_layer, older_layer


def run_compare(project_id: str, other_id: str, kind: str) -> dict:
    db = SessionLocal()
    try:
        project, other, newer_layer, older_layer = compare_layers(db, project_id, other_id, kind)
        clip = clip_for(db, project)
        # La desecación va primero: si falla, no queda una diferencia nueva a medias.
        dry = desiccation(newer_layer.cog_path, older_layer.cog_path, clip) if kind == "ndre" else None
        dst = project_dir(settings.data_dir, project.id) / KIND_FILES["difference"]
        stats = write_difference(newer_layer.cog_path, older_layer.cog_path, dst, clip)
        upsert_layer(db, project.id, "difference", dst, dst.name)
        result = DesiccationOut(
            other_id=other.id,
            other_name=other.name,
            kind=kind,
            mean_diff=stats["mean"],
            gain_pct=stats["gain_pct"],
            loss_pct=stats["loss_pct"],
        )
        db.query(Zone).filter(Zone.project_id == project.id, Zone.role == "still_green").delete()
        if dry is not None:
            result.ndre_drop = dry["ndre_drop"]
            result.still_green_pct = dry["still_green_pct"]
            result.still_green_ha = dry["still_green_ha"]
            geom = dry.get("still_green_geojson")
            if geom:
                area_ha = dry["still_green_ha"] or 0
                db.add(
                    Zone(
                        project_id=project.id,
                        name="Sigue verde",
                        role="still_green",
                        class_key="sigue_verde",
                        color="#22c55e",
                        description=f"NDRE ≥ {STILL_GREEN_LABEL:.1f} respecto de {other.name}",
                        geojson=dumps(geom),
                        area_m2=area_ha * 10_000,
                        area_ha=area_ha,
                    )
                )
        project.desiccation_json = result.model_dump_json()
        db.add(project)
        db.commit()
        db.refresh(project)
        return cultivo_payload(db, project).model_dump(mode="json")
    finally:
        db.close()
