from sqlalchemy.orm import Session

from app.core.errors import NotFound
from app.models import Project


def load_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise NotFound("Proyecto no encontrado")
    return project
