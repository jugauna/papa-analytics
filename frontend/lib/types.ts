export type UserRole = "admin" | "editor" | "visor";

export type AppVersion = {
  version: string;
  commit: string;
  built: string;
};

export type AuthUser = {
  id: string;
  username: string;
  role: UserRole;
  active: boolean;
  created_at: string;
  online?: boolean;
};

export type LoginEvent = {
  id: string;
  username: string;
  ok: boolean;
  reason: string;
  ip: string;
  created_at: string;
};

export type LoginEventPage = {
  items: LoginEvent[];
  total: number;
  page: number;
  pages: number;
};

export type LayerKind = "orthomosaic" | "multispectral" | "dsm" | "vari" | "tgi" | "ndvi" | "ndre" | "difference";

export type Layer = {
  id: string;
  project_id: string;
  kind: LayerKind;
  filename: string;
  cog_path: string;
  crs: string;
  bounds: [number, number, number, number];
  width: number;
  height: number;
  band_count: number;
  value_min: number;
  value_max: number;
  gsd_cm?: number | null;
  file_bytes?: number;
  tile_url: string;
  preview_url: string;
  created_at: string;
};

export type Weather = {
  date?: string | null;
  hour?: string | null;
  temperature_c?: number | null;
  humidity?: number | null;
  precipitation_mm?: number | null;
  cloud_cover?: number | null;
  wind_kmh?: number | null;
  weather_code?: number | null;
  label?: string;
  source?: string;
};

export type Project = {
  id: string;
  name: string;
  notes: string;
  created_at: string;
  updated_at: string;
  has_orthomosaic: boolean;
  has_dsm: boolean;
  has_vari: boolean;
  layer_count: number;
  zone_count: number;
  layers?: Layer[];
  flight_started_at?: string | null;
  flight_ended_at?: string | null;
  flight_duration_seconds?: number;
  flight_lat?: number | null;
  flight_lon?: number | null;
  weather?: Weather | null;
  weather_sky?: string;
  field_id?: string;
  buffer_m?: number;
  canopy_pct?: number | null;
  canopy_kind?: string;
};

export type ZoneRole = "annotation" | "boundary" | "vari_class" | "exclusion" | "still_green";

export type Zone = {
  id: string;
  project_id: string;
  name: string;
  role?: ZoneRole;
  class_key?: string;
  color: string;
  description: string;
  geojson: GeoJSON.Polygon | GeoJSON.MultiPolygon;
  area_m2: number;
  area_ha: number;
  dose?: number | null;
  created_at: string;
};

export type Histogram = {
  kind: string;
  bins: number[];
  counts: number[];
  min: number;
  max: number;
  mean: number;
  std: number;
  visible_mean?: number;
  visible_std?: number;
  clipped?: boolean;
};

export type ZoneStats = {
  zone_id: string;
  layer_kind: string;
  min: number | null;
  max: number | null;
  mean: number | null;
  std: number | null;
  count: number;
};

export type CultivoFlight = {
  id: string;
  name: string;
  flight_started_at?: string | null;
  canopy_pct?: number | null;
  canopy_kind?: string;
  ndvi_mean?: number | null;
  vari_mean?: number | null;
  has_lot?: boolean;
};

export type Cultivo = {
  buffer_m: number;
  field_id: string;
  field_name: string;
  canopy_pct?: number | null;
  canopy_kind: string;
  canopy_stale?: boolean;
  flights: CultivoFlight[];
  desiccation?: {
    other_id?: string;
    other_name?: string;
    kind?: string;
    ndre_drop?: number | null;
    still_green_pct?: number | null;
    still_green_ha?: number | null;
    mean_diff?: number | null;
    gain_pct?: number | null;
    loss_pct?: number | null;
  } | null;
  doses: {
    zone_id: string;
    name: string;
    area_ha: number;
    dose?: number | null;
    total: number;
    cost?: number | null;
  }[];
  dose_total: number;
  dose_product?: string;
  dose_unit?: "kg" | "L";
  dose_price?: number | null;
  dose_cost?: number | null;
  dose_cost_ha?: number | null;
  series_stale?: boolean;
  has_lot?: boolean;
};

export type SamplePoint = {
  name: string;
  zone_id: string;
  zone: string;
  color: string;
  lon: number;
  lat: number;
};

export type DrawTool = "pan" | "polygon" | "rectangle" | "circle";

export type OdmStatus = {
  available: boolean;
  url: string;
  engine: string;
  remote?: boolean;
  label?: string;
  detail: string;
};

export type OdmJob = {
  id: string;
  project_id: string;
  odm_uuid: string;
  status: string;
  progress: number;
  message: string;
  preset: string;
  sensor?: Sensor;
  image_count: number;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
  elapsed_seconds?: number;
  updated_at: string;
};

export type Sensor = "rgb" | "ms";

export type IncomingFolder = {
  name: string;
  images: number;
  rgb: number;
  ms: number;
};

export type DepositoFlight = {
  name: string;
  files: number;
  images: number;
  rgb: number;
  ms: number;
  bytes: number;
  updated_at: string;
  mosaicos: number;
};

export type DepositoFile = {
  name: string;
  bytes: number;
  skipped?: boolean;
  updated_at?: string;
};
