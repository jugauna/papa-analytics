import json

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_project, require_editor
from app.core.config import settings
from app.core.db import SessionLocal, get_db
from app.models import Field, Layer, Project, User, Zone
from app.schemas import (
    CultivoFlight,
    CultivoOut,
    DesiccationOut,
    DoseLine,
    SamplePointOut,
    TaskStartOut,
)
from app.services.background import start_task
from app.services.cog import project_dir
from app.services.cultivo import (
    analysis_geometry,
    canopy_percent,
    desiccation,
    DOSE_UNITS,
    dose_cost,
    dose_total,
    field_label,
    index_mean,
    series_key,
    vra_zip,
    write_difference,
)
from app.services.flight import as_utc
from app.services.layers import KIND_FILES, upsert_layer
from app.services.downloads import attachment, download_name
from app.services.muestreo import sample_points, to_gpx, to_kml
from app.services.zonal import dumps

router = APIRouter(dependencies=[Depends(get_current_user)])


def clip_for(db: Session, project: Project) -> dict | None:
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    try:
        return analysis_geometry(zones, project.buffer_m or 0)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


SERIES_KINDS = ("ndvi", "vari")


def _flight_clip(flight: Project) -> tuple[dict | None, bool]:
    """Lote efectivo del vuelo. False si el margen o las exclusiones lo dejan vacío."""
    try:
        return analysis_geometry(list(flight.zones), flight.buffer_m or 0), True
    except ValueError:
        return None, False


def _index_cache(flight: Project) -> dict:
    try:
        data = json.loads(flight.index_json or "{}")
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def _canopy_key(flight: Project, kind: str, clip: dict | None) -> str | None:
    layer = _layer(flight, kind) if kind else None
    return series_key(layer.cog_path, layer.file_bytes or 0, clip) if layer else None


def _canopy_fresh(flight: Project, cache: dict, clip: dict | None, ok: bool) -> bool:
    """La canopia vale mientras no cambien el índice, el lote, el margen ni las exclusiones."""
    if flight.canopy_pct is None or not ok:
        return False
    stored = (cache.get("canopy") or {}).get("key")
    return stored is not None and stored == _canopy_key(flight, flight.canopy_kind or "", clip)


def _measure_canopy(flight: Project, clip: dict | None, cache: dict) -> None:
    kind = "ndvi" if _layer(flight, "ndvi") else "vari" if _layer(flight, "vari") else ""
    if not kind:
        raise HTTPException(status_code=400, detail="Generá NDVI o VARI primero")
    flight.canopy_pct = canopy_percent(_layer(flight, kind).cog_path, kind, clip)
    flight.canopy_kind = kind
    cache["canopy"] = {"key": _canopy_key(flight, kind, clip)}
    flight.index_json = json.dumps(cache)


def _flight_point(flight: Project) -> tuple[CultivoFlight, bool]:
    """El punto de la curva y si le falta recalcular algún promedio."""
    clip, ok = _flight_clip(flight)
    cache = _index_cache(flight)
    means: dict[str, float | None] = {}
    stale = False
    for kind in SERIES_KINDS:
        layer = _layer(flight, kind)
        entry = cache.get(kind) or {}
        if layer is None or not ok:
            means[kind] = None
            continue
        if entry.get("key") == series_key(layer.cog_path, layer.file_bytes or 0, clip):
            means[kind] = entry.get("mean")
        else:
            means[kind] = None
            stale = True
    canopy_fresh = _canopy_fresh(flight, cache, clip, ok)
    if flight.canopy_pct is not None and not canopy_fresh:
        stale = True
    point = CultivoFlight(
        id=flight.id,
        name=flight.name,
        flight_started_at=as_utc(flight.flight_started_at),
        canopy_pct=flight.canopy_pct if canopy_fresh else None,
        canopy_kind=flight.canopy_kind or "",
        ndvi_mean=means["ndvi"],
        vari_mean=means["vari"],
        has_lot=clip is not None,
    )
    return point, stale


def _field_flights(db: Session, project: Project) -> list[Project]:
    if not project.field_id:
        return []
    flights = db.query(Project).filter(Project.field_id == project.field_id).all()
    flights.sort(key=lambda item: as_utc(item.flight_started_at) or as_utc(item.created_at))
    return flights


def cultivo_payload(db: Session, project: Project) -> CultivoOut:
    field = db.get(Field, project.field_id) if project.field_id else None
    points = [_flight_point(item) for item in _field_flights(db, project)]
    zones = list(project.zones) if project.zones else db.query(Zone).filter(Zone.project_id == project.id).all()
    classes = [zone for zone in zones if (zone.role or "") == "vari_class"]
    price = project.dose_price
    cost, cost_ha = dose_cost(zones, price)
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
        canopy_stale=project.canopy_pct is not None
        and not _canopy_fresh(project, _index_cache(project), *_flight_clip(project)),
        flights=[point for point, _ in points],
        series_stale=any(stale for _, stale in points),
        has_lot=any((zone.role or "") == "boundary" for zone in zones),
        desiccation=DesiccationOut(**raw) if raw else None,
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


def apply_dose_product(project: Project, product: str | None, unit: str | None, price: float | None, fields: set[str]) -> None:
    if "dose_product" in fields:
        project.dose_product = (product or "").strip()[:80]
    if "dose_unit" in fields:
        if unit not in DOSE_UNITS:
            raise HTTPException(status_code=400, detail="La unidad es kg o L")
        project.dose_unit = unit
    if "dose_price" in fields:
        # Sin precio vuelve a None: el panel deja de mostrar el costo.
        project.dose_price = price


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
    try:
        _measure_canopy(project, clip_for(db, project), _index_cache(project))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.add(project)
    db.commit()
    db.refresh(project)
    return cultivo_payload(db, project)


def refresh_series(project_id: str) -> dict:
    """Completa el promedio de NDVI y VARI, y la canopia que falte, en cada vuelo del lote."""
    db = SessionLocal()
    try:
        project = get_project(db, project_id)
        for flight in _field_flights(db, project):
            clip, ok = _flight_clip(flight)
            if not ok:
                continue
            cache = _index_cache(flight)
            for kind in SERIES_KINDS:
                layer = _layer(flight, kind)
                if layer is None:
                    cache.pop(kind, None)
                    continue
                key = series_key(layer.cog_path, layer.file_bytes or 0, clip)
                if (cache.get(kind) or {}).get("key") == key:
                    continue
                try:
                    mean = index_mean(layer.cog_path, clip)
                except (ValueError, OSError):
                    # El lote no pisa el raster: queda sin punto y no se vuelve a intentar.
                    mean = None
                cache[kind] = {"key": key, "mean": mean}
            flight.index_json = json.dumps(cache)
            if not _canopy_fresh(flight, cache, clip, ok) and any(_layer(flight, k) for k in SERIES_KINDS):
                try:
                    _measure_canopy(flight, clip, cache)
                except (ValueError, OSError):
                    pass
            db.commit()
        db.refresh(project)
        return cultivo_payload(db, project).model_dump(mode="json")
    finally:
        db.close()


@router.post("/{project_id}/series", response_model=TaskStartOut)
def update_series(
    project_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    if not project.field_id:
        raise HTTPException(status_code=400, detail="Poné un nombre de lote para armar la curva")
    project_id = project.id
    task = start_task(project_id, lambda: refresh_series(project_id))
    return TaskStartOut(id=task.id, status=task.status)


def _compare_layers(db: Session, project_id: str, other_id: str, kind: str):
    if kind not in {"ndvi", "ndre"}:
        raise HTTPException(status_code=400, detail="La diferencia es de NDVI o NDRE")
    project = get_project(db, project_id)
    other = get_project(db, other_id)
    if not project.field_id or project.field_id != other.field_id:
        raise HTTPException(status_code=400, detail="Los dos vuelos tienen que ser del mismo lote")
    newer_layer = _layer(project, kind)
    older_layer = _layer(other, kind)
    if newer_layer is None or older_layer is None:
        raise HTTPException(status_code=400, detail=f"Los dos vuelos necesitan {field_label(kind)}")
    return project, other, newer_layer, older_layer


def run_compare(project_id: str, other_id: str, kind: str) -> dict:
    db = SessionLocal()
    try:
        project, other, newer_layer, older_layer = _compare_layers(db, project_id, other_id, kind)
        clip = clip_for(db, project)
        # La desecación va primero: si falla, no queda una diferencia nueva a medias.
        dry = None
        if kind == "ndre":
            try:
                dry = desiccation(newer_layer.cog_path, older_layer.cog_path, clip)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        dst = project_dir(settings.data_dir, project.id) / KIND_FILES["difference"]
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
        if dry is not None:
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
        return cultivo_payload(db, project).model_dump(mode="json")
    finally:
        db.close()


@router.post("/{project_id}/compare", response_model=TaskStartOut)
def compare_flights(
    project_id: str,
    other_id: str = Query(...),
    kind: str = Query("ndvi"),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    # La desecación con NDRE tarda decenas de segundos en un mosaico grande: corre aparte.
    project, other, _, _ = _compare_layers(db, project_id, other_id, kind)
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
    try:
        payload = vra_zip(zones, project.dose_price)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        payload,
        media_type="application/zip",
        headers={"Content-Disposition": attachment(download_name(project.name, "zip", "_dosis"))},
    )


def _points(db: Session, project: Project, per_zone: int) -> list[dict]:
    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    try:
        return sample_points(zones, project.buffer_m or 0, per_zone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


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
