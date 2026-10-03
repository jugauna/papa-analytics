from pathlib import Path
from shutil import copyfileobj, rmtree

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, selectinload
from starlette.background import BackgroundTask

from app.api.deps import get_current_user, get_project, require_editor
from app.core.config import settings
from app.core.db import get_db
from app.models import Project, User, Zone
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
from app.services.background import get_task, start_task
from app.services.cog import project_dir, to_cog
from app.services.cultivo import analysis_geometry
from app.services.downloads import download_name
from app.services.flight import as_utc, duration_seconds, ensure_project_context, set_flight_date, weather_dict
from app.services.indices import histogram
from app.services.informe import report_path, run_report, save_report_inputs
from app.services.layers import (
    KIND_FILES,
    adopt_shared_rasters,
    check_index_request,
    compute_indices,
    fill_missing_layer_stats,
    layer_out,
    upsert_layer,
)
from app.services.sample_raster import write_sample_field
from app.services.seguimiento import apply_dose_product, assign_field
from app.services.weather import normalize_sky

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


def _with_children(db: Session, project_id: str) -> Project:
    project = (
        db.query(Project)
        .options(selectinload(Project.layers), selectinload(Project.zones))
        .filter(Project.id == project_id)
        .one_or_none()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return project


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
    project = _with_children(db, project_id)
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
        assign_field(db, project, payload.field_name)
    if "flight_started_at" in payload.model_fields_set:
        set_flight_date(project, payload.flight_started_at)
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
    return _detail(_with_children(db, project.id), _titiler_public(titiler))


@router.post("/{project_id}/indices", response_model=TaskStartOut)
def generate_indices(
    project_id: str,
    payload: IndexRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    project = get_project(db, project_id)
    kinds = check_index_request(project, payload.indices)
    project_id = project.id
    task = start_task(project_id, lambda: compute_indices(project_id, kinds))
    return TaskStartOut(id=task.id, status=task.status)


@router.get("/{project_id}/tasks/{task_id}", response_model=TaskOut)
def project_task(project_id: str, task_id: str):
    return TaskOut(**get_task(project_id, task_id))


@router.get("/{project_id}/layers/{kind}/histogram", response_model=HistogramOut)
def layer_histogram(
    project_id: str,
    kind: str,
    bins: int = Query(48, ge=4, le=256),
    vmin: float | None = None,
    vmax: float | None = None,
    db: Session = Depends(get_db),
):
    project = get_project(db, project_id)
    layer = next((item for item in project.layers if item.kind == kind), None)
    if not layer:
        raise HTTPException(status_code=404, detail="Capa no encontrada")
    zones = db.query(Zone).filter(Zone.project_id == project_id).all()
    has_lot = any(zone.role == "boundary" for zone in zones)
    clip = analysis_geometry(zones, project.buffer_m or 0) if has_lot else None
    data = histogram(layer.cog_path, bins=bins, vmin=vmin, vmax=vmax, clip=clip)
    return HistogramOut(kind=kind, **data)


@router.post("/{project_id}/reports/pdf", response_model=TaskStartOut)
def create_report(
    project_id: str,
    payload: ReportRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    project = get_project(db, project_id)
    # El visor baja el informe pero no cambia las notas ni el cielo guardados.
    if user.role in {"admin", "editor"}:
        save_report_inputs(db, project, payload)
    project_id = project.id
    task = start_task(project_id, lambda: run_report(project_id, payload))
    return TaskStartOut(id=task.id, status=task.status)


@router.get("/{project_id}/reports/{name}")
def download_report(project_id: str, name: str, filename: str = Query("informe.pdf")):
    path = report_path(project_id, name)
    if path is None:
        raise HTTPException(status_code=404, detail="El informe ya se descargó o no existe")
    # Se borra apenas sale: el informe no queda en el servidor.
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=download_name(Path(filename).stem, "pdf"),
        background=BackgroundTask(path.unlink, missing_ok=True),
    )
