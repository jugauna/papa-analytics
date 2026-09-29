from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import Project, User
from app.services.auth import session_user, touch_session

COOKIE_KWARGS = {
    "httponly": True,
    "samesite": "lax",
    "secure": settings.cookie_secure,
    "path": "/",
    "max_age": max(1, settings.session_days) * 86400,
}


def get_project(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    return project


def get_current_user(request: Request, db: Session = Depends(get_db)):
    token = request.cookies.get(settings.cookie_name)
    user = session_user(db, token, touch=True)
    if not user:
        raise HTTPException(status_code=401, detail="Iniciá sesión")
    try:
        yield user
    finally:
        touch_session(db, token, force=True)


def require_editor(user: User = Depends(get_current_user)) -> User:
    if user.role not in {"admin", "editor"}:
        raise HTTPException(status_code=403, detail="No tenés permiso para editar")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Solo el administrador")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
EditorUser = Annotated[User, Depends(require_editor)]
AdminUser = Annotated[User, Depends(require_admin)]
