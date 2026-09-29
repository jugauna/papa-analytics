from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.orm import Session

from app.api.deps import COOKIE_KWARGS, get_current_user, require_admin
from app.core.config import settings
from app.core.db import get_db
from app.models import AuthSession, User
from app.schemas import (
    AuthStatusOut,
    LoginEventOut,
    LoginEventPageOut,
    LoginRequest,
    UserCreate,
    UserOut,
    UserUpdate,
)
from app.services.auth import (
    ROLES,
    client_ip,
    create_session,
    create_user,
    get_user_by_username,
    hash_password,
    list_login_events,
    record_login,
    revoke_session,
    user_count,
    user_is_online,
    validate_password,
    verify_password,
)

router = APIRouter()


def _user_out(user: User, db: Session | None = None) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        role=user.role,
        active=user.active,
        created_at=user.created_at,
        online=user_is_online(db, user.id) if db else False,
    )


def _set_session(response: Response, token: str) -> None:
    response.set_cookie(settings.cookie_name, token, **COOKIE_KWARGS)


@router.get("/status", response_model=AuthStatusOut)
def auth_status(db: Session = Depends(get_db)):
    return AuthStatusOut(needs_setup=user_count(db) == 0)


@router.post("/setup", response_model=UserOut)
def setup_admin(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    if user_count(db):
        raise HTTPException(status_code=400, detail="Ya hay un administrador")
    try:
        user = create_user(db, payload.username, payload.password, role="admin")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    session = create_session(db, user)
    record_login(db, username=user.username, ok=True, reason="", ip=client_ip(request), user_id=user.id)
    _set_session(response, session.id)
    return _user_out(user, db)


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    ip = client_ip(request)
    user = get_user_by_username(db, payload.username)
    if not user:
        record_login(db, username=payload.username, ok=False, reason="usuario inexistente", ip=ip)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    if not user.active:
        record_login(db, username=user.username, ok=False, reason="inactivo", ip=ip, user_id=user.id)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    if not verify_password(payload.password, user.password_hash):
        record_login(db, username=user.username, ok=False, reason="contraseña", ip=ip, user_id=user.id)
        raise HTTPException(status_code=401, detail="Usuario o contraseña incorrectos")
    session = create_session(db, user)
    record_login(db, username=user.username, ok=True, reason="", ip=ip, user_id=user.id)
    _set_session(response, session.id)
    return _user_out(user, db)


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    revoke_session(db, request.cookies.get(settings.cookie_name))
    response.delete_cookie(settings.cookie_name, path="/")
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _user_out(user, db)


@router.get("/accesos", response_model=LoginEventPageOut)
def list_accesos(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    rows, total = list_login_events(db, page=page, page_size=page_size)
    pages = max(1, ceil(total / page_size)) if total else 1
    return LoginEventPageOut(
        items=[
            LoginEventOut(
                id=row.id,
                username=row.username,
                ok=row.ok,
                reason=row.reason,
                ip=row.ip,
                created_at=row.created_at,
            )
            for row in rows
        ],
        total=total,
        page=page,
        pages=pages,
    )


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    rows = db.query(User).order_by(User.created_at.asc()).all()
    return [_user_out(row, db) for row in rows]


@router.post("/users", response_model=UserOut)
def add_user(payload: UserCreate, db: Session = Depends(get_db), _: User = Depends(require_admin)):
    if get_user_by_username(db, payload.username):
        raise HTTPException(status_code=400, detail="Ese usuario ya existe")
    try:
        user = create_user(db, payload.username, payload.password, payload.role)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(user)
    return _user_out(user, db)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: str,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if payload.role is not None:
        if payload.role not in ROLES:
            raise HTTPException(status_code=400, detail="Rol inválido")
        if user.id == admin.id and payload.role != "admin":
            raise HTTPException(status_code=400, detail="No podés quitarte el rol admin")
        user.role = payload.role
    if payload.active is not None:
        if user.id == admin.id and not payload.active:
            raise HTTPException(status_code=400, detail="No podés desactivar tu propio usuario")
        user.active = payload.active
        if not user.active:
            db.query(AuthSession).filter(AuthSession.user_id == user.id).delete()
    if payload.password:
        try:
            user.password_hash = hash_password(validate_password(payload.password))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    db.commit()
    db.refresh(user)
    return _user_out(user, db)
