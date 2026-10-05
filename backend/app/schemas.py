from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str
    password: str


class UserCreate(BaseModel):
    username: str
    password: str
    role: str = "editor"


class UserUpdate(BaseModel):
    role: str | None = None
    active: bool | None = None
    password: str | None = None


class UserOut(BaseModel):
    id: str
    username: str
    role: str
    active: bool
    created_at: datetime
    online: bool = False


class AuthStatusOut(BaseModel):
    needs_setup: bool


class LoginEventOut(BaseModel):
    id: str
    username: str
    ok: bool
    reason: str
    ip: str
    created_at: datetime


class LoginEventPageOut(BaseModel):
    items: list[LoginEventOut]
    total: int
    page: int
    pages: int


class ProjectCreate(BaseModel):
    name: str = "Proyecto sin nombre"
    notes: str = ""


class ProjectUpdate(BaseModel):
    name: str | None = None
    notes: str | None = None
    weather_sky: str | None = None
    buffer_m: float | None = None
    field_name: str | None = None
    dose_product: str | None = Field(default=None, max_length=80)
    dose_unit: str | None = None
    dose_price: float | None = Field(default=None, ge=0)
    # Fecha del vuelo cargada a mano: un GeoTIFF importado no trae fotos de dónde leerla.
    flight_started_at: datetime | None = None


class LayerOut(BaseModel):
    id: str
    project_id: str
    kind: str
    filename: str
    cog_path: str
    crs: str
    bounds: list[float]
    width: int
    height: int
    band_count: int
    value_min: float
    value_max: float
    gsd_cm: float | None = None
    file_bytes: int = 0
    tile_url: str
    preview_url: str
    created_at: datetime

    class Config:
        from_attributes = True


class WeatherOut(BaseModel):
    model_config = {"extra": "ignore", "from_attributes": True}

    date: str | None = None
    hour: str | None = None
    temperature_c: float | None = None
    humidity: float | None = None
    precipitation_mm: float | None = None
    cloud_cover: float | None = None
    wind_kmh: float | None = None
    weather_code: int | None = None
    label: str = ""
    source: str = ""


class ProjectOut(BaseModel):
    id: str
    name: str
    notes: str
    created_at: datetime
    updated_at: datetime
    has_orthomosaic: bool = False
    has_dsm: bool = False
    has_vari: bool = False
    layer_count: int = 0
    zone_count: int = 0
    flight_started_at: datetime | None = None
    flight_ended_at: datetime | None = None
    flight_duration_seconds: float = 0
    flight_lat: float | None = None
    flight_lon: float | None = None
    weather: WeatherOut | None = None
    weather_sky: str = ""
    field_id: str = ""
    field_name: str = ""
    buffer_m: float = 0
    canopy_pct: float | None = None
    canopy_kind: str = ""

    class Config:
        from_attributes = True


class ProjectDetail(ProjectOut):
    layers: list[LayerOut] = Field(default_factory=list)


class ZoneCreate(BaseModel):
    name: str = "ÁREA"
    role: str = "annotation"
    class_key: str = ""
    color: str = "#f472b6"
    description: str = ""
    geojson: dict


class ZoneUpdate(BaseModel):
    name: str | None = None
    role: str | None = None
    class_key: str | None = None
    color: str | None = None
    description: str | None = None
    geojson: dict | None = None
    dose: float | None = None


class ZoneOut(BaseModel):
    id: str
    project_id: str
    name: str
    role: str = "annotation"
    class_key: str = ""
    color: str
    description: str
    geojson: dict
    area_m2: float
    area_ha: float
    dose: float | None = None
    created_at: datetime


class ZoneStatsOut(BaseModel):
    zone_id: str
    layer_kind: str
    min: float | None = None
    max: float | None = None
    mean: float | None = None
    std: float | None = None
    count: int = 0


class HistogramOut(BaseModel):
    kind: str
    bins: list[float]
    counts: list[int]
    min: float
    max: float
    mean: float
    std: float
    visible_mean: float = 0
    visible_std: float = 0
    clipped: bool = False


class IndexRequest(BaseModel):
    indices: list[str] = Field(default_factory=lambda: ["vari"])


class TaskStartOut(BaseModel):
    id: str
    status: str


class TaskOut(BaseModel):
    id: str
    status: str
    message: str = ""
    result: Any = None


class OdmStatusOut(BaseModel):
    available: bool
    url: str
    engine: str = ""  # "surco", "odm" o vacío si el motor no contesta
    remote: bool = False
    label: str = "NodeODM"
    detail: str = ""


class OdmJobOut(BaseModel):
    id: str
    project_id: str
    odm_uuid: str
    status: str
    progress: float
    message: str
    preset: str
    sensor: str = "rgb"
    image_count: int
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    elapsed_seconds: float = 0
    updated_at: datetime


class DepositoCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class DepositoFlightOut(BaseModel):
    name: str
    files: int
    images: int
    rgb: int = 0
    ms: int = 0
    bytes: int
    updated_at: datetime
    mosaicos: int = 0


class DepositoFileOut(BaseModel):
    name: str
    bytes: int
    skipped: bool = False
    updated_at: datetime | None = None


class DepositoDeleteOut(BaseModel):
    ok: bool = True
    name: str
    files: int = 0
    bytes: int = 0
    mosaicos: int = 0


class CultivoFlight(BaseModel):
    id: str
    name: str
    flight_started_at: datetime | None = None
    canopy_pct: float | None = None
    canopy_kind: str = ""
    ndvi_mean: float | None = None
    vari_mean: float | None = None
    has_lot: bool = False


class DesiccationOut(BaseModel):
    other_id: str = ""
    other_name: str = ""
    kind: str = ""
    ndre_drop: float | None = None
    still_green_pct: float | None = None
    still_green_ha: float | None = None
    mean_diff: float | None = None
    gain_pct: float | None = None
    loss_pct: float | None = None


class DoseLine(BaseModel):
    zone_id: str
    name: str
    area_ha: float
    dose: float | None = None
    total: float = 0
    cost: float | None = None


class CultivoOut(BaseModel):
    buffer_m: float = 0
    field_id: str = ""
    field_name: str = ""
    canopy_pct: float | None = None
    canopy_kind: str = ""
    # Medida con otro lote, margen o índice: hay que volver a medir.
    canopy_stale: bool = False
    flights: list[CultivoFlight] = Field(default_factory=list)
    desiccation: DesiccationOut | None = None
    doses: list[DoseLine] = Field(default_factory=list)
    dose_total: float = 0
    dose_product: str = ""
    dose_unit: str = "kg"
    dose_price: float | None = None
    # Costo total y por hectárea de las zonas de clase. None sin precio.
    dose_cost: float | None = None
    dose_cost_ha: float | None = None
    series_stale: bool = False
    has_lot: bool = False


class SamplePointOut(BaseModel):
    name: str
    zone_id: str
    zone: str
    color: str
    lon: float
    lat: float


class ReportRequest(BaseModel):
    notes: str = ""
    include_rgb: bool = True
    include_vari: bool = True
    include_dsm: bool = False
    rgb_image: str | None = None
    vari_image: str | None = None
    vari_min: float | None = None
    vari_max: float | None = None
    colormap: str = "rdylgn"
    weather_sky: str | None = None
    index_kind: str = ""
    # 0: sin página de puntos de muestreo.
    samples_per_zone: int = Field(default=0, ge=0, le=10)
