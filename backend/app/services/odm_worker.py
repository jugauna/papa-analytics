from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import settings
from app.core.db import SessionLocal
from app.models import PhotogrammetryJob
from app.services.cog import project_dir, to_cog
from app.services.layers import KIND_FILES, upsert_layer
from app.services.odm import (
    SENSOR_LABELS,
    assert_preset_applied,
    cancel_task,
    commit_task,
    create_task,
    downscale_jpegs,
    explain_failure,
    fetch_odm_rasters,
    job_options,
    list_images,
    normalize_info,
    odm_available,
    odm_engine,
    task_info,
    upload_images,
)

log = logging.getLogger("odm-worker")
_running: set[str] = set()
_lock = threading.Lock()


def _set(job: PhotogrammetryJob, **kwargs) -> None:
    for key, value in kwargs.items():
        setattr(job, key, value)
    if job.status in {"completed", "failed", "canceled"} and job.finished_at is None:
        job.finished_at = datetime.now(timezone.utc)


def start_job(job_id: str) -> None:
    with _lock:
        if job_id in _running:
            return
        _running.add(job_id)
    thread = threading.Thread(target=_run, args=(job_id,), daemon=True, name=f"odm-{job_id[:8]}")
    thread.start()


def resume_active_jobs() -> None:
    db = SessionLocal()
    try:
        jobs = (
            db.query(PhotogrammetryJob)
            .filter(PhotogrammetryJob.status.in_(["queued", "uploading", "running", "ingesting"]))
            .all()
        )
        for job in jobs:
            start_job(job.id)
    finally:
        db.close()


def request_cancel(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(PhotogrammetryJob, job_id)
        if not job:
            return
        if job.odm_uuid:
            try:
                cancel_task(job.odm_uuid)
            except Exception:
                pass
        _set(job, status="canceled", message="Cancelado por el usuario")
        db.commit()
    finally:
        db.close()


def _ingest_multispectral(db, job: PhotogrammetryJob, folder: Path) -> None:
    from app.services.multispectral import normalize_multispectral

    raw, raw_dsm = fetch_odm_rasters(job.odm_uuid, folder / "odm_ms")
    try:
        _set(job, message="Ordenando bandas G, R, RE, NIR…")
        db.commit()
        ordered = normalize_multispectral(raw, folder / "multispectral_raw.tif")
        _set(job, message="Convirtiendo multiespectral a COG…")
        db.commit()
        cog = to_cog(ordered, folder / KIND_FILES["multispectral"])
        ordered.unlink(missing_ok=True)
        upsert_layer(db, job.project_id, "multispectral", cog, "odm_orthophoto_ms.tif")
    except Exception as exc:
        _set(job, status="failed", message=f"Multiespectral listo en ODM pero falló la ingesta: {exc}"[:700])
        db.commit()
        return
    finally:
        raw.unlink(missing_ok=True)
        if raw_dsm is not None:
            raw_dsm.unlink(missing_ok=True)
    _set(job, status="completed", progress=100, message="Multiespectral listo (G, R, RE, NIR)")
    db.commit()


def _run(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(PhotogrammetryJob, job_id)
        if not job or job.status in {"completed", "canceled"}:
            return

        ok, detail = odm_available()
        if not ok:
            _set(job, status="failed", message=detail)
            db.commit()
            return

        sensor = job.sensor or "rgb"
        images = list_images(Path(job.images_dir), sensor)
        if len(images) < 3:
            _set(job, status="failed", message="Hacen falta al menos 3 fotos con GPS")
            db.commit()
            return

        options = job_options(job.preset, sensor)
        if not job.odm_uuid:
            _set(job, status="uploading", message="Creando tarea en NodeODM…", progress=1)
            db.commit()
            job.odm_uuid = create_task(options)
            db.commit()

        if job.status in {"queued", "uploading"}:
            # Surco busca los puntos en su propia copia achicada y necesita las fotos enteras,
            # con su XMP (calibración de fábrica de la lente y ángulo de la cámara): no se achican.
            if job.preset == "rapido" and sensor == "rgb" and odm_engine() != "surco":
                _set(job, status="uploading", message="Redimensionando fotos a 2048 px…", image_count=len(images))
                db.commit()
                downscale_jpegs(images, 2048)
                images = list_images(Path(job.images_dir), sensor)
            _set(
                job,
                status="uploading",
                message=f"Subiendo {len(images)} fotos {SENSOR_LABELS[sensor]} a NodeODM…",
                image_count=len(images),
            )
            db.commit()
            upload_images(job.odm_uuid, images)
            commit_task(job.odm_uuid)
            try:
                assert_preset_applied(task_info(job.odm_uuid), options)
            except RuntimeError as exc:
                try:
                    cancel_task(job.odm_uuid)
                except Exception:
                    pass
                _set(job, status="failed", message=str(exc))
                db.commit()
                return
            _set(job, status="running", progress=5, message="Reconstrucción 3D / ortomosaico…")
            db.commit()

        while True:
            db.refresh(job)
            if job.status == "canceled":
                return
            info = task_info(job.odm_uuid)
            status, progress, message = normalize_info(info)
            if status == "failed":
                message = explain_failure(job.odm_uuid, message)
            _set(
                job,
                status="running" if status in {"queued", "running"} else status,
                progress=max(job.progress, progress),
                message=message or job.message,
            )
            db.commit()
            if status in {"completed", "failed", "canceled"}:
                break
            time.sleep(5)

        if job.status != "completed":
            return

        _set(job, status="ingesting", progress=95, message="Descargando ortomosaico (all.zip)…")
        db.commit()
        folder = project_dir(settings.data_dir, job.project_id)
        if sensor == "ms":
            _ingest_multispectral(db, job, folder)
            return
        try:
            raw_rgb, raw_dsm = fetch_odm_rasters(job.odm_uuid, folder)
            _set(job, message="Convirtiendo ortomosaico a COG…")
            db.commit()
            cog = to_cog(raw_rgb, folder / KIND_FILES["orthomosaic"])
            upsert_layer(db, job.project_id, "orthomosaic", cog, "odm_orthophoto.tif")
            raw_rgb.unlink(missing_ok=True)
        except Exception as exc:
            _set(job, status="failed", message=f"Ortomosaico listo en ODM pero falló la ingesta: {exc}")
            db.commit()
            return

        if raw_dsm is not None:
            try:
                dsm_cog = to_cog(raw_dsm, folder / KIND_FILES["dsm"])
                upsert_layer(db, job.project_id, "dsm", dsm_cog, "odm_dsm.tif")
                raw_dsm.unlink(missing_ok=True)
            except Exception as exc:
                log.warning("DSM no disponible: %s", exc)

        try:
            from app.services.flight import apply_flight_meta

            apply_flight_meta(db, job.project_id, Path(job.images_dir) if job.images_dir else None)
        except Exception as exc:
            log.warning("No se pudieron extraer metadatos de vuelo: %s", exc)

        job.finished_at = datetime.now(timezone.utc)
        done = "Ortomosaico y DSM listos" if raw_dsm is not None else "Ortomosaico listo"
        _set(job, status="completed", progress=100, message=done)
        db.commit()
    except Exception as exc:
        log.exception("Job ODM falló")
        try:
            job = db.get(PhotogrammetryJob, job_id)
            if job:
                _set(job, status="failed", message=str(exc)[:500])
                db.commit()
        except Exception:
            pass
    finally:
        db.close()
        with _lock:
            _running.discard(job_id)
