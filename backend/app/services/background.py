"""Cálculos largos fuera del request.

Cloudflare cierra la conexión a los 100 s (error 524). El índice, las zonas, el lote, las
lecturas, la curva, la comparación y el informe de un mosaico grande tardan más, así que el
POST responde enseguida y el hilo sigue. El estado queda en la tabla `tasks`: un reinicio
del backend no deja al navegador esperando un cálculo que ya no existe.
"""

from __future__ import annotations

import json
import logging
import threading
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

from app.core.db import SessionLocal
from app.core.errors import Conflict, NotFound
from app.models import Task

log = logging.getLogger("tasks")
_GUARD = threading.Lock()
KEEP = timedelta(days=1)
INTERRUPTED = "Se reinició el servidor durante el cálculo. Volvé a pedirlo."


def _finish(task_id: str, status: str, message: str = "", result: object = None) -> None:
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None:
            return
        task.status = status
        task.message = message[:500]
        task.result_json = json.dumps(result) if result is not None else ""
        db.commit()
    finally:
        db.close()


def start_task(project_id: str, work) -> Task:
    """Uno por proyecto a la vez. `work` corre en un hilo y devuelve algo serializable a JSON."""
    db = SessionLocal()
    try:
        with _GUARD:
            db.query(Task).filter(
                Task.status != "running",
                Task.created_at < datetime.now(timezone.utc) - KEEP,
            ).delete()
            busy = db.query(Task).filter(Task.project_id == project_id, Task.status == "running").first()
            if busy:
                raise Conflict("Ya hay un cálculo en curso en este proyecto")
            task = Task(id=uuid.uuid4().hex, project_id=project_id)
            db.add(task)
            db.commit()
            db.refresh(task)
            db.expunge(task)
    finally:
        db.close()

    def run() -> None:
        try:
            result = work()
        except HTTPException as exc:
            _finish(task.id, "failed", str(exc.detail))
        except ValueError as exc:
            _finish(task.id, "failed", str(exc))
        except Exception as exc:  # noqa: BLE001
            log.exception("Falló el cálculo %s", task.id)
            _finish(task.id, "failed", str(exc))
        else:
            _finish(task.id, "completed", result=result)

    threading.Thread(target=run, name=f"papa-{task.id[:8]}", daemon=True).start()
    return task


def get_task(project_id: str, task_id: str) -> dict:
    db = SessionLocal()
    try:
        task = db.get(Task, task_id)
        if task is None or task.project_id != project_id:
            raise NotFound("Cálculo no encontrado")
        return {
            "id": task.id,
            "status": task.status,
            "message": task.message or "",
            "result": json.loads(task.result_json) if task.result_json else None,
        }
    finally:
        db.close()


def fail_interrupted_tasks() -> int:
    """Al arrancar no corre ningún hilo: lo que quedó "running" se cortó con el reinicio."""
    db = SessionLocal()
    try:
        count = (
            db.query(Task)
            .filter(Task.status == "running")
            .update({Task.status: "failed", Task.message: INTERRUPTED})
        )
        db.commit()
        return count
    finally:
        db.close()
