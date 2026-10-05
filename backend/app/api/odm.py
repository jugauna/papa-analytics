from datetime import datetime, timezone
from pathlib import Path
from shutil import copy2, copyfileobj

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_project, require_editor
from app.core.config import settings
from app.core.db import get_db
from app.models import PhotogrammetryJob, User
from app.schemas import OdmJobOut, OdmStatusOut
from app.services.cog import project_dir
from app.services.odm import (
    IMAGE_EXTS,
    PRESETS,
    SENSOR_LABELS,
    SENSORS,
    count_by_sensor,
    explain_failure,
    extract_zip,
    image_sensor,
    list_images,
    odm_available,
    odm_engine,
    odm_is_remote,
    odm_label,
    resolve_incoming,
)
from app.services.odm_worker import request_cancel, start_job

router = APIRouter(dependencies=[Depends(get_current_user)])


def _aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _elapsed_seconds(job: PhotogrammetryJob) -> float:
    start = _aware(job.started_at) or _aware(job.created_at)
    if start is None:
        return 0.0
    end = _aware(job.finished_at)
    if end is None and job.status in {"completed", "failed", "canceled"}:
        end = _aware(job.updated_at)
    if end is None:
        end = datetime.now(timezone.utc)
    return max(0.0, (end - start).total_seconds())


def _is_generic_failure(message: str) -> bool:
    text = (message or "").strip().lower()
    return text in {"", "cannot process dataset", "processing failed"}


def _enrich_failed_job(job: PhotogrammetryJob, db: Session) -> None:
    if job.status != "failed" or not job.odm_uuid or not _is_generic_failure(job.message):
        return
    detailed = explain_failure(job.odm_uuid, job.message)
    if detailed and detailed != job.message:
        job.message = detailed
        db.add(job)
        db.commit()
        db.refresh(job)


def _job_out(job: PhotogrammetryJob) -> OdmJobOut:
    return OdmJobOut(
        id=job.id,
        project_id=job.project_id,
        odm_uuid=job.odm_uuid,
        status=job.status,
        progress=job.progress,
        message=job.message,
        preset=job.preset,
        sensor=job.sensor or "rgb",
        image_count=job.image_count,
        created_at=job.created_at,
        started_at=job.started_at or job.created_at,
        finished_at=job.finished_at,
        elapsed_seconds=_elapsed_seconds(job),
        updated_at=job.updated_at,
    )


@router.get("/status", response_model=OdmStatusOut)
def odm_status():
    ok, detail = odm_available()
    return OdmStatusOut(
        available=ok,
        url=settings.nodeodm_url,
        engine=odm_engine() if ok else "",
        remote=odm_is_remote(),
        label=odm_label(),
        detail=detail,
    )


@router.get("/incoming")
def list_incoming():
    settings.incoming_dir.mkdir(parents=True, exist_ok=True)
    folders = []
    for path in sorted(settings.incoming_dir.iterdir()):
        if path.is_dir():
            images = list_images(path)
            counts = count_by_sensor(images)
            folders.append({"name": path.name, "images": len(images), **counts})
    return {"folders": folders}


@router.get("/jobs/{project_id}", response_model=list[OdmJobOut])
def list_jobs(project_id: str, db: Session = Depends(get_db)):
    get_project(db, project_id)
    jobs = (
        db.query(PhotogrammetryJob)
        .filter(PhotogrammetryJob.project_id == project_id)
        .order_by(PhotogrammetryJob.created_at.desc())
        .all()
    )
    if jobs:
        _enrich_failed_job(jobs[0], db)
    return [_job_out(job) for job in jobs]


@router.get("/jobs/{project_id}/{job_id}", response_model=OdmJobOut)
def get_job(project_id: str, job_id: str, db: Session = Depends(get_db)):
    get_project(db, project_id)
    job = db.get(PhotogrammetryJob, job_id)
    if not job or job.project_id != project_id:
        raise HTTPException(status_code=404, detail="Trabajo no encontrado")
    _enrich_failed_job(job, db)
    return _job_out(job)


# Sin async: copiar fotos y abrir el ZIP corre en un hilo aparte.
@router.post("/jobs/{project_id}", response_model=OdmJobOut)
def create_job(
    project_id: str,
    preset: str = Form("notebook"),
    sensor: str = Form("rgb"),
    incoming: str = Form(""),
    files: list[UploadFile] | None = File(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(require_editor),
):
    files = files or []
    project = get_project(db, project_id)
    ok, detail = odm_available()
    if not ok:
        hint = (
            "Encendé la Yoga: el cosido para la web lo hace Surco (Papa Field → Configuración → Cosido para la web)"
            if odm_is_remote()
            else "Levantá NodeODM con: docker compose --profile odm up -d"
        )
        raise HTTPException(status_code=503, detail=f"{detail}. {hint}")
    if preset not in PRESETS:
        raise HTTPException(status_code=400, detail="preset debe ser rapido, notebook o calidad")
    if sensor not in SENSORS:
        raise HTTPException(status_code=400, detail="sensor debe ser rgb o ms")
    if sensor == "ms":
        preset = "multiespectral"

    dest = project_dir(settings.data_dir, project.id) / ("flight_ms" if sensor == "ms" else "flight")
    dest.mkdir(parents=True, exist_ok=True)
    for child in dest.glob("*"):
        if child.is_file():
            child.unlink()

    if incoming.strip():
        try:
            source = resolve_incoming(incoming.strip())
        except (ValueError, FileNotFoundError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if sensor == "ms":
            dest = source
        else:
            for image in list_images(source, sensor):
                copy2(image, dest / image.name)
    else:
        if not files:
            raise HTTPException(status_code=400, detail="Subí fotos, un ZIP o elegí una carpeta en data/incoming")
        for upload in files:
            name = Path(upload.filename or "upload.bin").name
            suffix = Path(name).suffix.lower()
            target = dest / name
            with target.open("wb") as out:
                copyfileobj(upload.file, out)
            if suffix == ".zip":
                extract_zip(target, dest)
                target.unlink(missing_ok=True)
            elif suffix not in IMAGE_EXTS:
                target.unlink(missing_ok=True)
        for image in list_images(dest):
            if image_sensor(image) != sensor:
                image.unlink(missing_ok=True)

    images = list_images(dest, sensor)
    if len(images) < 3:
        other = "ms" if sensor == "rgb" else "rgb"
        source_counts = count_by_sensor(list_images(source)) if incoming.strip() else {}
        extra = ""
        if source_counts.get(other):
            extra = f" La carpeta tiene {source_counts[other]} fotos {SENSOR_LABELS[other]}."
        raise HTTPException(
            status_code=400,
            detail=f"Se encontraron {len(images)} fotos {SENSOR_LABELS[sensor]}. Mínimo 3 con GPS.{extra}",
        )

    job = PhotogrammetryJob(
        project_id=project.id,
        status="queued",
        preset=preset,
        sensor=sensor,
        image_count=len(images),
        images_dir=str(dest),
        message=f"{len(images)} fotos {SENSOR_LABELS[sensor]} listas. En cola…",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    start_job(job.id)
    return _job_out(job)


@router.post("/jobs/{project_id}/{job_id}/cancel", response_model=OdmJobOut)
def cancel_job(
    project_id: str, job_id: str, db: Session = Depends(get_db), _: User = Depends(require_editor)
):
    get_project(db, project_id)
    job = db.get(PhotogrammetryJob, job_id)
    if not job or job.project_id != project_id:
        raise HTTPException(status_code=404, detail="Trabajo no encontrado")
    request_cancel(job_id)
    db.refresh(job)
    return _job_out(job)
