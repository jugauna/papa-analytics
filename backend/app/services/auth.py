from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone

import bcrypt
from sqlalchemy.orm import Session

from app.core.config import settings
from fastapi import Request

from app.models import AuthSession, LoginEvent, User
from app.core.errors import UserError

ROLES = ("admin", "editor", "visor")
USERNAME_RE = re.compile(r"^[a-zA-Z0-9._-]{3,40}$")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def normalize_username(value: str) -> str:
    return (value or "").strip().lower()


def validate_username(value: str) -> str:
    username = normalize_username(value)
    if not USERNAME_RE.match(username):
        raise UserError("Usuario: 3–40 caracteres (letras, números, . _ -)")
    return username


def validate_password(value: str) -> str:
    if len(value or "") < 8:
        raise UserError("La contraseña debe tener al menos 8 caracteres")
    return value


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def file_access_token(path: str) -> str:
    digest = hmac.new(
        settings.auth_secret.encode("utf-8"),
        path.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return digest[:40]


def verify_file_token(path: str, token: str) -> bool:
    expected = file_access_token(path)
    return hmac.compare_digest(expected, token or "")


def user_count(db: Session) -> int:
    return db.query(User).count()


def get_user_by_username(db: Session, username: str) -> User | None:
    return db.query(User).filter(User.username == normalize_username(username)).one_or_none()


def create_user(db: Session, username: str, password: str, role: str = "editor") -> User:
    if role not in ROLES:
        raise UserError("Rol inválido")
    user = User(
        username=validate_username(username),
        password_hash=hash_password(validate_password(password)),
        role=role,
        active=True,
    )
    db.add(user)
    db.flush()
    return user


def bootstrap_admin(db: Session) -> User | None:
    if user_count(db):
        return None
    password = (settings.bootstrap_admin_password or "").strip()
    if not password:
        return None
    user = create_user(
        db,
        settings.bootstrap_admin_user or "admin",
        password,
        role="admin",
    )
    db.commit()
    return user


def as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def idle_delta() -> timedelta:
    return timedelta(minutes=max(1, settings.session_idle_minutes))


def online_cutoff() -> datetime:
    return utcnow() - timedelta(seconds=max(15, settings.session_online_seconds))


def create_session(db: Session, user: User) -> AuthSession:
    now = utcnow()
    db.query(AuthSession).filter(AuthSession.user_id == user.id, AuthSession.expires_at < now).delete()
    session = AuthSession(
        user_id=user.id,
        created_at=now,
        last_seen=now,
        expires_at=now + timedelta(days=max(1, settings.session_days)),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def _session_row(db: Session, token: str | None) -> AuthSession | None:
    if not token:
        return None
    row = db.get(AuthSession, token)
    if not row:
        return None
    now = utcnow()
    expires = as_utc(row.expires_at)
    last_seen = as_utc(row.last_seen) or as_utc(row.created_at) or now
    if (expires and expires < now) or last_seen + idle_delta() < now:
        db.delete(row)
        db.commit()
        return None
    return row


def touch_session(db: Session, token: str | None, *, force: bool = False) -> None:
    row = db.get(AuthSession, token) if token else None
    if not row:
        return
    now = utcnow()
    last_seen = as_utc(row.last_seen)
    if not force and last_seen and now - last_seen < timedelta(seconds=15):
        return
    row.last_seen = now
    db.commit()


def session_user(db: Session, token: str | None, *, touch: bool = False) -> User | None:
    row = _session_row(db, token)
    if not row:
        return None
    user = db.get(User, row.user_id)
    if not user or not user.active:
        return None
    if touch:
        touch_session(db, token)
    return user


def user_is_online(db: Session, user_id: str) -> bool:
    cutoff = online_cutoff()
    rows = db.query(AuthSession).filter(AuthSession.user_id == user_id).all()
    for row in rows:
        last_seen = as_utc(row.last_seen) or as_utc(row.created_at)
        if last_seen and last_seen >= cutoff:
            return True
    return False


def client_ip(request: Request) -> str:
    cf = (request.headers.get("cf-connecting-ip") or "").strip()
    if cf:
        return cf[:80]
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return forwarded[:80]
    host = request.client.host if request.client else ""
    return (host or "")[:80]


def record_login(
    db: Session,
    *,
    username: str,
    ok: bool,
    reason: str = "",
    ip: str = "",
    user_id: str | None = None,
) -> None:
    db.add(
        LoginEvent(
            username=normalize_username(username)[:80],
            user_id=user_id,
            ok=ok,
            reason=(reason or "")[:80],
            ip=(ip or "")[:80],
        )
    )
    db.commit()


def list_login_events(db: Session, page: int = 1, page_size: int = 50) -> tuple[list[LoginEvent], int]:
    page = max(1, page)
    page_size = min(100, max(1, page_size))
    query = db.query(LoginEvent).order_by(LoginEvent.created_at.desc())
    total = query.count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    return rows, total


def revoke_session(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.get(AuthSession, token)
    if row:
        db.delete(row)
        db.commit()
