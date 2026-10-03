import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.core.types import UTCDateTime


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(16), default="editor")  # admin | editor | visor
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)

    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    last_seen: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime())

    user: Mapped[User] = relationship(back_populates="sessions")


class LoginEvent(Base):
    __tablename__ = "login_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    username: Mapped[str] = mapped_column(String(80), default="")
    user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    ok: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(String(80), default="")
    ip: Mapped[str] = mapped_column(String(80), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, index=True)


class Field(Base):
    __tablename__ = "fields"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    name: Mapped[str] = mapped_column(String(200), default="Proyecto sin nombre")
    notes: Mapped[str] = mapped_column(Text, default="")
    flight_started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    flight_ended_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    flight_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    flight_lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    weather_json: Mapped[str] = mapped_column(Text, default="")
    weather_sky: Mapped[str] = mapped_column(String(40), default="")
    field_id: Mapped[str] = mapped_column(String(36), default="")
    buffer_m: Mapped[float] = mapped_column(Float, default=0)
    canopy_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    canopy_kind: Mapped[str] = mapped_column(String(16), default="")
    desiccation_json: Mapped[str] = mapped_column(Text, default="")
    # Promedio de NDVI y VARI en el lote, por índice, con la huella del raster y del recorte.
    index_json: Mapped[str] = mapped_column(Text, default="")
    # Producto de la prescripción: la dosis de cada zona va en esta unidad por hectárea.
    dose_product: Mapped[str] = mapped_column(String(80), default="")
    dose_unit: Mapped[str] = mapped_column(String(8), default="kg")
    dose_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    # Última vez que se buscaron fecha, centro y clima del vuelo. Evita recorrer el disco en cada apertura.
    context_checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    layers: Mapped[list["Layer"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    zones: Mapped[list["Zone"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    jobs: Mapped[list["PhotogrammetryJob"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )


class Layer(Base):
    __tablename__ = "layers"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))  # orthomosaic | dsm | vari | tgi
    filename: Mapped[str] = mapped_column(String(260), default="")
    cog_path: Mapped[str] = mapped_column(String(500))
    crs: Mapped[str] = mapped_column(String(80), default="")
    west: Mapped[float] = mapped_column(Float, default=0)
    south: Mapped[float] = mapped_column(Float, default=0)
    east: Mapped[float] = mapped_column(Float, default=0)
    north: Mapped[float] = mapped_column(Float, default=0)
    width: Mapped[int] = mapped_column(Integer, default=0)
    height: Mapped[int] = mapped_column(Integer, default=0)
    band_count: Mapped[int] = mapped_column(Integer, default=1)
    value_min: Mapped[float] = mapped_column(Float, default=0)
    value_max: Mapped[float] = mapped_column(Float, default=0)
    gsd_cm: Mapped[float | None] = mapped_column(Float, nullable=True)
    file_bytes: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)

    project: Mapped[Project] = relationship(back_populates="layers")


class Zone(Base):
    __tablename__ = "zones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(200), default="ÁREA")
    role: Mapped[str] = mapped_column(String(24), default="annotation")  # boundary | vari_class | annotation | exclusion | still_green
    class_key: Mapped[str] = mapped_column(String(32), default="")
    color: Mapped[str] = mapped_column(String(16), default="#f472b6")
    description: Mapped[str] = mapped_column(Text, default="")
    geojson: Mapped[str] = mapped_column(Text)
    area_m2: Mapped[float] = mapped_column(Float, default=0)
    area_ha: Mapped[float] = mapped_column(Float, default=0)
    dose: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)

    project: Mapped[Project] = relationship(back_populates="zones")


class PhotogrammetryJob(Base):
    __tablename__ = "odm_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    odm_uuid: Mapped[str] = mapped_column(String(64), default="")
    status: Mapped[str] = mapped_column(String(24), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0)
    message: Mapped[str] = mapped_column(Text, default="")
    preset: Mapped[str] = mapped_column(String(24), default="notebook")
    sensor: Mapped[str] = mapped_column(String(8), default="rgb")  # rgb | ms
    image_count: Mapped[int] = mapped_column(Integer, default=0)
    images_dir: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    started_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)

    project: Mapped[Project] = relationship(back_populates="jobs")


class Task(Base):
    """Un cálculo en segundo plano. Queda en la base para sobrevivir al reinicio del backend."""

    __tablename__ = "tasks"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    project_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running | completed | failed
    message: Mapped[str] = mapped_column(Text, default="")
    result_json: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=_now, onupdate=_now)
