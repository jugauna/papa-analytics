"""Cálculos largos fuera del request.

Cloudflare cierra la conexión a los 100 s (error 524). El índice, las zonas, el
lote y las lecturas de un mosaico grande tardan más, así que el POST responde
enseguida y el hilo sigue.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field

from fastapi import HTTPException

_GUARD = threading.Lock()
_TASKS: dict[str, "Task"] = {}


@dataclass
class Task:
    id: str
    project_id: str
    status: str = "running"
    message: str = ""
    result: object = None
    created: float = field(default_factory=time.time)


def _prune(now: float) -> None:
    stale = [
        key
        for key, task in _TASKS.items()
        if task.status != "running" and now - task.created > 3600
    ]
    for key in stale:
        _TASKS.pop(key, None)


def start_task(project_id: str, work) -> Task:
    with _GUARD:
        _prune(time.time())
        for task in _TASKS.values():
            if task.project_id == project_id and task.status == "running":
                raise HTTPException(status_code=409, detail="Ya hay un cálculo en curso en este proyecto")
        task = Task(id=uuid.uuid4().hex, project_id=project_id)
        _TASKS[task.id] = task

    def run() -> None:
        try:
            task.result = work()
            task.status = "completed"
        except HTTPException as exc:
            task.message = str(exc.detail)
            task.status = "failed"
        except Exception as exc:
            task.message = str(exc)[:500]
            task.status = "failed"

    threading.Thread(target=run, name=f"papa-{task.id[:8]}", daemon=True).start()
    return task


def get_task(project_id: str, task_id: str) -> Task:
    task = _TASKS.get(task_id)
    if task is None or task.project_id != project_id:
        raise HTTPException(status_code=404, detail="Cálculo no encontrado")
    return task
