import type {
  AuthUser,
  Cultivo,
  SamplePoint,
  Histogram,
  DepositoFile,
  DepositoFlight,
  IncomingFolder,
  Layer,
  LoginEventPage,
  OdmJob,
  OdmStatus,
  Project,
  Sensor,
  UserRole,
  Zone,
  ZoneStats,
} from "./types";

function redirectLogin() {
  if (typeof window === "undefined") return;
  if (!window.location.pathname.startsWith("/login")) {
    window.location.href = "/login";
  }
}

async function waitTask<T>(projectId: string, taskId: string): Promise<T> {
  const started = Date.now();
  for (;;) {
    const task = await req(`/api/projects/${projectId}/tasks/${taskId}`).then(
      parse<{ status: string; message: string; result: T }>,
    );
    if (task.status === "completed") return task.result;
    if (task.status === "failed") throw new Error(task.message || "Falló el cálculo");
    if (Date.now() - started > 20 * 60 * 1000) {
      throw new Error("Sigue calculando en el servidor. Recargá el proyecto en un momento.");
    }
    await new Promise((resolve) => setTimeout(resolve, 2000));
  }
}

/** Un archivo del backend. Si falla, el error trae el detalle que mandó el servidor. */
async function blob(res: Response): Promise<Blob> {
  if (!res.ok) await parse<never>(res);
  return res.blob();
}

async function req(input: string, init?: RequestInit): Promise<Response> {
  return fetch(input, { credentials: "include", ...init });
}

async function parse<T>(res: Response, authRedirect = true): Promise<T> {
  if (res.status === 401 && authRedirect) {
    redirectLogin();
  }
  const raw = await res.text();
  if (!res.ok) {
    let detail = res.statusText || `Error ${res.status}`;
    if (raw) {
      try {
        const body = JSON.parse(raw);
        const value = body?.detail ?? body;
        if (typeof value === "string") detail = value;
        else if (Array.isArray(value)) detail = value.map((item) => item?.msg ?? String(item)).join(". ");
        else detail = JSON.stringify(value);
      } catch {
        detail = raw.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim().slice(0, 300) || detail;
      }
    }
    throw new Error(detail);
  }
  return raw ? (JSON.parse(raw) as T) : (undefined as T);
}

export const api = {
  health: () => req("/health").then((res) => parse<{ ok: boolean; odm?: boolean; odm_detail?: string }>(res, false)),

  authStatus: () => req("/api/auth/status").then((res) => parse<{ needs_setup: boolean }>(res, false)),

  me: () => req("/api/auth/me").then((res) => parse<AuthUser>(res, false)),

  login: (username: string, password: string) =>
    req("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    }).then((res) => parse<AuthUser>(res, false)),

  setup: (username: string, password: string) =>
    req("/api/auth/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    }).then((res) => parse<AuthUser>(res, false)),

  logout: () => req("/api/auth/logout", { method: "POST" }).then((res) => parse<{ ok: boolean }>(res, false)),

  listUsers: () => req("/api/auth/users").then(parse<AuthUser[]>),

  listAccesos: (page = 1) =>
    req(`/api/auth/accesos?page=${page}&page_size=50`).then(parse<LoginEventPage>),

  createUser: (username: string, password: string, role: UserRole) =>
    req("/api/auth/users", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password, role }),
    }).then(parse<AuthUser>),

  updateUser: (id: string, data: { role?: UserRole; active?: boolean; password?: string }) =>
    req(`/api/auth/users/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then(parse<AuthUser>),

  odmStatus: () => req("/api/odm/status").then(parse<OdmStatus>),

  listDeposito: () => req("/api/deposito/vuelos").then(parse<DepositoFlight[]>),

  createDepositoFlight: (name: string) =>
    req("/api/deposito/vuelos", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }).then(parse<DepositoFlight>),

  getDepositoFlight: (name: string) =>
    req(`/api/deposito/vuelos/${encodeURIComponent(name)}`).then(
      parse<{ flight: DepositoFlight; files: DepositoFile[] }>,
    ),

  deleteDepositoFlight: (name: string) =>
    req(`/api/deposito/vuelos/${encodeURIComponent(name)}`, { method: "DELETE" }).then(
      parse<{ ok: boolean; name: string; files: number; bytes: number; mosaicos: number }>,
    ),

  uploadDepositoFile: (name: string, file: File, onProgress?: (ratio: number) => void) =>
    new Promise<DepositoFile>((resolve, reject) => {
      const form = new FormData();
      form.append("file", file);
      const xhr = new XMLHttpRequest();
      xhr.open("POST", `/api/deposito/vuelos/${encodeURIComponent(name)}/archivos`);
      xhr.withCredentials = true;
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable) onProgress?.(event.loaded / event.total);
      };
      xhr.onload = () => {
        try {
          const body = xhr.responseText ? JSON.parse(xhr.responseText) : {};
          if (xhr.status === 401) {
            redirectLogin();
            reject(new Error("Iniciá sesión"));
            return;
          }
          if (xhr.status < 200 || xhr.status >= 300) {
            reject(new Error(body.detail || xhr.statusText || "Falló la subida"));
            return;
          }
          resolve(body as DepositoFile);
        } catch (err) {
          reject(err instanceof Error ? err : new Error("Falló la subida"));
        }
      };
      xhr.onerror = () => reject(new Error("No se pudo conectar"));
      xhr.send(form);
    }),

  odmIncoming: () => req("/api/odm/incoming").then(parse<{ folders: IncomingFolder[] }>),

  listOdmJobs: (projectId: string) => req(`/api/odm/jobs/${projectId}`).then(parse<OdmJob[]>),

  getOdmJob: (projectId: string, jobId: string) =>
    req(`/api/odm/jobs/${projectId}/${jobId}`).then(parse<OdmJob>),

  startOdmJob: async (
    projectId: string,
    payload: { preset: string; sensor?: Sensor; files?: File[]; incoming?: string },
  ) => {
    const form = new FormData();
    form.append("preset", payload.preset);
    form.append("sensor", payload.sensor || "rgb");
    if (payload.incoming) form.append("incoming", payload.incoming);
    for (const file of payload.files || []) {
      form.append("files", file);
    }
    const res = await req(`/api/odm/jobs/${projectId}`, { method: "POST", body: form });
    return parse<OdmJob>(res);
  },

  cancelOdmJob: (projectId: string, jobId: string) =>
    req(`/api/odm/jobs/${projectId}/${jobId}/cancel`, { method: "POST" }).then(parse<OdmJob>),

  listProjects: () => req("/api/projects").then(parse<Project[]>),

  createProject: (name: string) =>
    req("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }).then(parse<Project>),

  getProject: (id: string) => req(`/api/projects/${id}`).then(parse<Project>),

  updateProject: (
    id: string,
    data: {
      name?: string;
      notes?: string;
      buffer_m?: number;
      field_name?: string;
      dose_product?: string;
      dose_unit?: "kg" | "L";
      dose_price?: number | null;
    },
  ) =>
    req(`/api/projects/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(data),
    }).then(parse<Project>),

  deleteProject: (id: string) =>
    req(`/api/projects/${id}`, { method: "DELETE" }).then(parse<{ ok: boolean }>),

  uploadRaster: async (projectId: string, file: File, kind: "orthomosaic" | "dsm") => {
    const form = new FormData();
    form.append("kind", kind);
    form.append("file", file);
    const res = await req(`/api/projects/${projectId}/rasters`, { method: "POST", body: form });
    return parse<Layer>(res);
  },

  createSample: (projectId: string) =>
    req(`/api/projects/${projectId}/rasters/sample`, { method: "POST" }).then(parse<Project>),

  generateIndices: async (projectId: string, indices: string[]) => {
    const task = await req(`/api/projects/${projectId}/indices`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ indices }),
    }).then(parse<{ id: string }>);
    return waitTask<Layer[]>(projectId, task.id);
  },

  histogram: (projectId: string, kind: string, vmin?: number, vmax?: number) => {
    const q = new URLSearchParams();
    if (vmin !== undefined) q.set("vmin", String(vmin));
    if (vmax !== undefined) q.set("vmax", String(vmax));
    const extra = q.toString();
    return req(`/api/projects/${projectId}/layers/${kind}/histogram${extra ? `?${extra}` : ""}`).then(
      parse<Histogram>,
    );
  },

  listZones: (projectId: string) => req(`/api/projects/${projectId}/zones`).then(parse<Zone[]>),

  createZone: (projectId: string, payload: Partial<Zone> & { geojson: GeoJSON.Geometry }) =>
    req(`/api/projects/${projectId}/zones`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(parse<Zone>),

  importBoundary: async (projectId: string, file: File) => {
    const form = new FormData();
    form.append("file", file);
    const res = await req(`/api/projects/${projectId}/zones/import`, { method: "POST", body: form });
    return parse<Zone>(res);
  },

  exportZones: async (projectId: string) => {
    return req(`/api/projects/${projectId}/zones/export`).then(parse<GeoJSON.FeatureCollection>);
  },

  autoVariZones: async (projectId: string, kind = "vari") => {
    const task = await req(`/api/projects/${projectId}/zones/auto-vari?kind=${encodeURIComponent(kind)}`, {
      method: "POST",
    }).then(parse<{ id: string }>);
    return waitTask<Zone[]>(projectId, task.id);
  },

  autoBoundary: async (projectId: string, kind = "vari") => {
    const task = await req(
      `/api/projects/${projectId}/zones/auto-boundary?kind=${encodeURIComponent(kind)}`,
      { method: "POST" },
    ).then(parse<{ id: string }>);
    return waitTask<Zone>(projectId, task.id);
  },

  readingZones: async (projectId: string, recipe: "barbecho" | "pastizal" | "papa") => {
    const task = await req(`/api/projects/${projectId}/zones/readings/${recipe}`, {
      method: "POST",
    }).then(parse<{ id: string }>);
    return waitTask<Zone[]>(projectId, task.id);
  },

  setBoundary: (projectId: string, zoneId: string) =>
    req(`/api/projects/${projectId}/zones/${zoneId}/as-boundary`, { method: "POST" }).then(
      parse<Zone>,
    ),

  updateZone: (projectId: string, zoneId: string, payload: Partial<Zone>) =>
    req(`/api/projects/${projectId}/zones/${zoneId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(parse<Zone>),

  deleteZone: (projectId: string, zoneId: string) =>
    req(`/api/projects/${projectId}/zones/${zoneId}`, { method: "DELETE" }).then(
      parse<{ ok: boolean }>,
    ),

  zoneStats: (projectId: string, zoneId: string, kind = "vari") =>
    req(`/api/projects/${projectId}/zones/${zoneId}/stats?kind=${kind}`).then(parse<ZoneStats>),

  cultivo: (projectId: string) => req(`/api/projects/${projectId}/cultivo`).then(parse<Cultivo>),

  refreshSeries: async (projectId: string) => {
    const task = await req(`/api/projects/${projectId}/series`, { method: "POST" }).then(
      parse<{ id: string; status: string }>,
    );
    return waitTask<Cultivo>(projectId, task.id);
  },

  samplePoints: (projectId: string, perZone: number) =>
    req(`/api/projects/${projectId}/muestreo?por_zona=${perZone}`).then(parse<SamplePoint[]>),

  sampleFile: async (projectId: string, perZone: number, format: "kml" | "gpx") => {
    return blob(await req(`/api/projects/${projectId}/muestreo.${format}?por_zona=${perZone}`));
  },

  measureCanopy: (projectId: string) =>
    req(`/api/projects/${projectId}/canopy`, { method: "POST" }).then(parse<Cultivo>),

  compareFlights: async (projectId: string, otherId: string, kind: "ndvi" | "ndre") => {
    const task = await req(
      `/api/projects/${projectId}/compare?other_id=${encodeURIComponent(otherId)}&kind=${kind}`,
      { method: "POST" },
    ).then(parse<{ id: string }>);
    return waitTask<Cultivo>(projectId, task.id);
  },

  exportVra: async (projectId: string) => {
    return blob(await req(`/api/projects/${projectId}/vra.zip`));
  },

  reportPdf: async (
    projectId: string,
    payload: {
      notes: string;
      include_rgb: boolean;
      include_vari: boolean;
      include_dsm: boolean;
      rgb_image?: string | null;
      vari_image?: string | null;
      vari_min?: number;
      vari_max?: number;
      colormap?: string;
      weather_sky?: string;
      index_kind?: string;
      samples_per_zone?: number;
    },
  ) => {
    // Se arma en segundo plano y se baja una vez: el servidor lo borra al enviarlo.
    const task = await req(`/api/projects/${projectId}/reports/pdf`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(parse<{ id: string }>);
    const done = await waitTask<{ file: string; filename: string }>(projectId, task.id);
    const query = new URLSearchParams({ filename: done.filename });
    return blob(await req(`/api/projects/${projectId}/reports/${done.file}?${query}`));
  },
};

export function geodesicAreaM2(ring: [number, number][]): number {
  if (ring.length < 3) return 0;
  const R = 6378137;
  let area = 0;
  for (let i = 0; i < ring.length; i += 1) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[(i + 1) % ring.length];
    area +=
      ((x2 * Math.PI) / 180 - (x1 * Math.PI) / 180) *
      (2 + Math.sin((y1 * Math.PI) / 180) + Math.sin((y2 * Math.PI) / 180));
  }
  return Math.abs((area * R * R) / 2);
}

export function geodesicDistanceM(a: [number, number], b: [number, number]): number {
  const R = 6378137;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const φ1 = toRad(a[1]);
  const φ2 = toRad(b[1]);
  const dφ = φ2 - φ1;
  const dλ = toRad(b[0] - a[0]);
  const h = Math.sin(dφ / 2) ** 2 + Math.cos(φ1) * Math.cos(φ2) * Math.sin(dλ / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function geodesicDestination(
  origin: [number, number],
  bearingDeg: number,
  distanceM: number,
): [number, number] {
  const R = 6378137;
  const δ = distanceM / R;
  const θ = (bearingDeg * Math.PI) / 180;
  const φ1 = (origin[1] * Math.PI) / 180;
  const λ1 = (origin[0] * Math.PI) / 180;
  const φ2 = Math.asin(Math.sin(φ1) * Math.cos(δ) + Math.cos(φ1) * Math.sin(δ) * Math.cos(θ));
  const λ2 =
    λ1 +
    Math.atan2(Math.sin(θ) * Math.sin(δ) * Math.cos(φ1), Math.cos(δ) - Math.sin(φ1) * Math.sin(φ2));
  return [((((λ2 * 180) / Math.PI + 540) % 360) - 180), (φ2 * 180) / Math.PI];
}

export function geodesicCircle(
  center: [number, number],
  radiusM: number,
  steps = 64,
): GeoJSON.Polygon {
  const ring: [number, number][] = [];
  for (let i = 0; i <= steps; i += 1) {
    ring.push(geodesicDestination(center, (i / steps) * 360, radiusM));
  }
  return { type: "Polygon", coordinates: [ring] };
}

export function ringRadiusM(ring: [number, number][]): number {
  if (ring.length < 4) return 0;
  const n = ring.length - 1;
  let lon = 0;
  let lat = 0;
  for (let i = 0; i < n; i += 1) {
    lon += ring[i][0];
    lat += ring[i][1];
  }
  return geodesicDistanceM([lon / n, lat / n], ring[0]);
}
