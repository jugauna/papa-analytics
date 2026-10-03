import json
import re
import uuid
from pathlib import Path
from shutil import copyfileobj, rmtree

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, get_project, require_editor
from app.core.config import settings
from app.core.db import SessionLocal, get_db
from app.models import Layer, Project, User, Zone
from app.schemas import (
    HistogramOut,
    IndexRequest,
    LayerOut,
    ProjectCreate,
    ProjectDetail,
    ProjectOut,
    ProjectUpdate,
    ReportRequest,
    TaskOut,
    TaskStartOut,
    WeatherOut,
)
from app.services.cog import project_dir, to_cog
from app.services.downloads import download_name
from app.services.flight import as_utc, duration_seconds, ensure_project_context, format_art, format_duration, weather_dict
from app.services.indices import compute_index, histogram
from app.services.layers import (
    KIND_FILES,
    adopt_shared_rasters,
    extra_qs,
    fill_missing_layer_stats,
    layer_out,
    upsert_layer,
)
from app.services.pdf import (
    CultivoReport,
    _decode_image,
    _fetch_preview,
    _weather_line,
    build_layer_pages,
    build_report,
    curve_png,
)
from app.services.sample_raster import write_sample_field
from app.services.weather import normalize_sky
from app.services.zoning import INDEX_LABELS
from app.services.cultivo import analysis_geometry
from app.services.background import get_task, start_task
router = APIRouter(dependencies=[Depends(get_current_user)])


def _titiler_public(host_hint: str | None) -> str:
    if host_hint:
        return host_hint.rstrip("/")
    return "http://localhost:8080"


def _project_out(project: Project) -> ProjectOut:
    kinds = {layer.kind for layer in project.layers}
    weather = weather_dict(project)
    return ProjectOut(
        id=project.id,
        name=project.name,
        notes=project.notes,
        created_at=project.created_at,
        updated_at=project.updated_at,
        has_orthomosaic="orthomosaic" in kinds,
        has_dsm="dsm" in kinds,
        has_vari="vari" in kinds,
        layer_count=len(project.layers),
        zone_count=len(project.zones),
        flight_started_at=as_utc(project.flight_started_at),
        flight_ended_at=as_utc(project.flight_ended_at),
        flight_duration_seconds=duration_seconds(project),
        flight_lat=project.flight_lat,
        flight_lon=project.flight_lon,
        weather=WeatherOut(**weather) if weather else None,
        weather_sky=project.weather_sky or "",
        field_id=project.field_id or "",
        buffer_m=project.buffer_m or 0,
        canopy_pct=project.canopy_pct,
        canopy_kind=project.canopy_kind or "",
    )


def _detail(project: Project, titiler_public: str) -> ProjectDetail:
    base = _project_out(project)
    return ProjectDetail(
        **base.model_dump(),
        layers=[layer_out(layer, titiler_public) for layer in project.layers],
    )


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    projects = (
        db.query(Project)
        .options(selectinload(Project.layers), selectinload(Project.zones))
        .order_by(Project.updated_at.desc())
        .all()
    )
    return [_project_out(p) for p in projects]


@router.post("", response_model=ProjectOut)
def create_project(
    payload: ProjectCreate, db: Session = Depends(get_db), _: User = Depends(require_editor)
):
    project = Project(name=payload.name.strip() or "Proyecto sin nombre", notes=payload.notes)
    db.add(project)
    db.commit()
    db.refresh(project)
    project_dir(settings.data_dir, project.id)
    return _project_out(project)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project_detail(
    project_id: str,
    titiler: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    project = (
        db.query(Project)
        .options(selectinload(Project.layers), selectinload(Project.zones))
        .filter(Project.id == project_id)
        .one_or_none()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    project = ensure_project_context(db, project)
    adopt_shared_rasters(db, project.id)
    db.expire(project, ["layers"])
    fill_missing_layer_stats(db, project.layers)
    return _detail(project, _titiler_public(titiler))


@router.patch("/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    if payload.name is not None:
        project.name = payload.name.strip() or project.name
    if payload.notes is not None:
        project.notes = payload.notes
    if payload.weather_sky is not None:
        project.weather_sky = normalize_sky(payload.weather_sky)
    if payload.buffer_m is not None:
        project.buffer_m = max(0.0, min(80.0, float(payload.buffer_m)))
    if payload.field_name is not None:
        from app.api.cultivo import assign_field

        assign_field(db, project, payload.field_name)
    from app.api.cultivo import apply_dose_product

    apply_dose_product(
        project, payload.dose_product, payload.dose_unit, payload.dose_price, payload.model_fields_set
    )
    db.commit()
    db.refresh(project)
    return _project_out(project)


@router.delete("/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db), _: User = Depends(require_editor)):
    project = get_project(db, project_id)
    folder = project_dir(settings.data_dir, project.id)
    db.delete(project)
    db.commit()
    if folder.exists():
        rmtree(folder, ignore_errors=True)
    return {"ok": True}


@router.get("/{project_id}/layers", response_model=list[LayerOut])
def list_layers(
    project_id: str,
    titiler: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    project = get_project(db, project_id)
    adopt_shared_rasters(db, project.id)
    db.expire(project, ["layers"])
    return [layer_out(layer, _titiler_public(titiler)) for layer in project.layers]


# Sin async: la copia y el paso a COG de un GeoTIFF grande corren en un hilo aparte.
@router.post("/{project_id}/rasters", response_model=LayerOut)
def upload_raster(
    project_id: str,
    kind: str = Form("orthomosaic"),
    file: UploadFile = File(...),
    titiler: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    kind = kind.lower()
    if kind not in {"orthomosaic", "dsm"}:
        raise HTTPException(status_code=400, detail="kind debe ser orthomosaic o dsm")
    folder = project_dir(settings.data_dir, project.id)
    suffix = Path(file.filename or "upload.tif").suffix or ".tif"
    raw_path = folder / f"{kind}_raw{suffix}"
    with raw_path.open("wb") as out:
        copyfileobj(file.file, out)
    cog_name = KIND_FILES[kind]
    try:
        cog_path = to_cog(raw_path, folder / cog_name)
    except Exception as exc:
        raw_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"No se pudo leer el GeoTIFF: {exc}") from exc
    raw_path.unlink(missing_ok=True)
    layer = upsert_layer(db, project.id, kind, cog_path, file.filename or cog_name)
    db.commit()
    db.refresh(layer)
    return layer_out(layer, _titiler_public(titiler))


@router.post("/{project_id}/rasters/sample", response_model=ProjectDetail)
def create_sample(
    project_id: str,
    titiler: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    folder = project_dir(settings.data_dir, project.id)
    rgb, dsm = write_sample_field(folder)
    upsert_layer(db, project.id, "orthomosaic", rgb, "muestra_ortomosaico.tif")
    upsert_layer(db, project.id, "dsm", dsm, "muestra_dsm.tif")
    db.commit()
    project = (
        db.query(Project)
        .options(selectinload(Project.layers), selectinload(Project.zones))
        .filter(Project.id == project.id)
        .one()
    )
    return _detail(project, _titiler_public(titiler))


def _compute_indices(project_id: str, kinds: list[str]) -> list[dict]:
    db = SessionLocal()
    try:
        project = get_project(db, project_id)
        rgb = next((layer for layer in project.layers if layer.kind == "orthomosaic"), None)
        ms = next((layer for layer in project.layers if layer.kind == "multispectral"), None)
        folder = project_dir(settings.data_dir, project.id)
        created: list[Layer] = []
        for kind in kinds:
            if kind in {"ndvi", "ndre"}:
                if not ms:
                    raise HTTPException(status_code=400, detail="Hace falta el ortomosaico multiespectral")
                source = ms.cog_path
            elif kind in {"vari", "tgi"}:
                if not rgb:
                    raise HTTPException(status_code=400, detail="Importá un ortomosaico RGB primero")
                source = rgb.cog_path
            else:
                raise HTTPException(status_code=400, detail=f"Índice no soportado: {kind}")
            cog_path = compute_index(source, folder / KIND_FILES[kind], kind)
            created.append(upsert_layer(db, project.id, kind, cog_path, KIND_FILES[kind]))
        db.commit()
        for layer in created:
            db.refresh(layer)
        return [layer_out(layer).model_dump(mode="json") for layer in created]
    finally:
        db.close()


@router.post("/{project_id}/indices", response_model=TaskStartOut)
def generate_indices(
    project_id: str,
    payload: IndexRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    rgb = next((layer for layer in project.layers if layer.kind == "orthomosaic"), None)
    ms = next((layer for layer in project.layers if layer.kind == "multispectral"), None)
    wanted = [k.lower() for k in payload.indices] or ["vari"]
    for kind in wanted:
        if kind in {"ndvi", "ndre"} and not ms:
            raise HTTPException(status_code=400, detail="Hace falta el ortomosaico multiespectral")
        if kind in {"vari", "tgi"} and not rgb:
            raise HTTPException(status_code=400, detail="Importá un ortomosaico RGB primero")
        if kind not in {"vari", "tgi", "ndvi", "ndre"}:
            raise HTTPException(status_code=400, detail=f"Índice no soportado: {kind}")
    kinds = list(wanted)
    project_id = project.id
    task = start_task(project_id, lambda: _compute_indices(project_id, kinds))
    return TaskStartOut(id=task.id, status=task.status)


@router.get("/{project_id}/tasks/{task_id}", response_model=TaskOut)
def project_task(project_id: str, task_id: str):
    task = get_task(project_id, task_id)
    return TaskOut(id=task.id, status=task.status, message=task.message, result=task.result)


@router.get("/{project_id}/layers/{kind}/histogram", response_model=HistogramOut)
def layer_histogram(
    project_id: str,
    kind: str,
    bins: int = 48,
    vmin: float | None = None,
    vmax: float | None = None,
    db: Session = Depends(get_db),
):
    project = get_project(db, project_id)
    layer = next((item for item in project.layers if item.kind == kind), None)
    if not layer:
        raise HTTPException(status_code=404, detail="Capa no encontrada")
    boundary = (
        db.query(Zone)
        .filter(Zone.project_id == project_id, Zone.role == "boundary")
        .one_or_none()
    )
    zones = db.query(Zone).filter(Zone.project_id == project_id).all()
    try:
        clip = analysis_geometry(zones, project.buffer_m or 0) if boundary else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    data = histogram(layer.cog_path, bins=bins, vmin=vmin, vmax=vmax, clip=clip)
    return HistogramOut(kind=kind, **data)


def _kind_in_text(text: str) -> str:
    for kind, label in INDEX_LABELS.items():
        if re.search(rf"\b{re.escape(label)}\b", text or ""):
            return kind
    return ""


def _pick_index(project: Project, zones: list[Zone], requested: str) -> tuple[Layer | None, str]:
    by_kind = {layer.kind: layer for layer in project.layers}
    counts: dict[str, int] = {}
    for zone in zones:
        if (zone.role or "") != "vari_class":
            continue
        kind = _kind_in_text(zone.description or "")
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


def _zone_tipo(zone: Zone, index_kind: str) -> str:
    role = zone.role or "annotation"
    if role == "boundary":
        return "Lote"
    if role != "vari_class":
        return "Área"
    kind = _kind_in_text(zone.description or "") or index_kind
    label = INDEX_LABELS.get(kind, "")
    return f"Zona {label}" if label else "Zona"


def _cultivo_report(db: Session, project: Project, zones: list[Zone], samples_per_zone: int) -> CultivoReport:
    from app.api.cultivo import cultivo_payload
    from app.services.muestreo import sample_points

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


@router.post("/{project_id}/reports/pdf")
def create_report(project_id: str, payload: ReportRequest, db: Session = Depends(get_db)):
    project = get_project(db, project_id)
    project = ensure_project_context(db, project)
    if payload.weather_sky is not None:
        project.weather_sky = normalize_sky(payload.weather_sky)
        db.add(project)
        db.commit()
        db.refresh(project)
    if payload.notes:
        project.notes = payload.notes
        db.add(project)
        db.commit()

    zones = db.query(Zone).filter(Zone.project_id == project.id).all()
    index_layer, index_kind = _pick_index(project, zones, payload.index_kind)
    rgb = next((layer for layer in project.layers if layer.kind == "orthomosaic"), None)
    dsm = next((layer for layer in project.layers if layer.kind == "dsm"), None)
    boundary = next((z for z in zones if z.role == "boundary"), None)
    try:
        clip = analysis_geometry(zones, project.buffer_m or 0) if boundary else None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    zone_rows = []
    for zone in zones:
        role = zone.role or "annotation"
        zone_rows.append(
            {
                "name": zone.name,
                "role": role,
                "tipo": _zone_tipo(zone, index_kind),
                "area_ha": zone.area_ha,
                "area_m2": zone.area_m2,
                "color": zone.color,
                "stats": {},
            }
        )

    from app.services.cog import titiler_file_url

    def _preview(layer, extra: str) -> bytes | None:
        return _fetch_preview(
            settings.titiler_internal_url,
            titiler_file_url(settings.backend_public_url, project.id, Path(layer.cog_path).name),
            extra,
        )

    rgb_preview = _preview(rgb, extra_qs(rgb)) if payload.include_rgb and rgb else None
    same_index = (payload.index_kind or "").lower() == index_kind
    index_extra = extra_qs(index_layer) if index_layer else ""
    if index_layer and same_index and payload.vari_min is not None and payload.vari_max is not None:
        index_extra = f"rescale={payload.vari_min},{payload.vari_max}&colormap_name={payload.colormap or 'rdylgn'}"
    vari_preview = _preview(index_layer, index_extra) if payload.include_vari and index_layer else None
    dsm_preview = _preview(dsm, extra_qs(dsm)) if payload.include_dsm and dsm else None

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
    weather = weather_dict(project)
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
        weather_line=_weather_line(weather, project.weather_sky),
        layers=pages,
        zone_image=_decode_image(payload.rgb_image or payload.vari_image),
        index_kind=index_kind,
        cultivo=_cultivo_report(db, project, zones, payload.samples_per_zone),
    )
    filename = download_name(project.name, "pdf")
    return FileResponse(
        dest,
        media_type="application/pdf",
        filename=filename,
        background=BackgroundTask(dest.unlink, missing_ok=True),
    )
