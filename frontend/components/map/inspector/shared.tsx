import type { Histogram, Zone, ZoneStats } from "@/lib/types";

export type Tab = "visual" | "anotaciones" | "info" | "reporte" | "cultivo";
export type IndexKind = "vari" | "tgi" | "ndvi" | "ndre";
export type Reading = "barbecho" | "pastizal" | "papa";

export const INDEX_LABELS: Record<string, string> = {
  vari: "VARI",
  tgi: "TGI",
  ndvi: "NDVI",
  ndre: "NDRE",
};

/** Cómo se ve el índice prendido. */
export type ViewControls = {
  opacity: number;
  setOpacity: (n: number) => void;
  histogram: Histogram | null;
  variRange: [number, number];
  setVariRange: (r: [number, number]) => void;
  colormap: string;
  setColormap: (c: string) => void;
  solid: boolean;
  setSolid: (v: boolean) => void;
  equalize: boolean;
  setEqualize: (v: boolean) => void;
  zoneKind: IndexKind | null;
};

/** Zonas guardadas y lo que se hace con ellas. */
export type ZoneControls = {
  selectedZoneId: string | null;
  setSelectedZoneId: (id: string | null) => void;
  stats: Record<string, ZoneStats>;
  onDelete: (id: string) => void;
  onAutoZones: () => void;
  onDetectLote: () => void;
  onReading: (recipe: Reading) => void;
  onImportLote: (file: File) => void;
  onExportZones: () => void;
  onPromoteBoundary: (id: string) => void;
};

/** El área que se está dibujando. */
export type DraftControls = {
  geom: GeoJSON.Polygon | null;
  name: string;
  setName: (s: string) => void;
  color: string;
  setColor: (s: string) => void;
  desc: string;
  setDesc: (s: string) => void;
  area: number;
  radius: number;
  onSave: () => void;
  onSaveLote: () => void;
  onCancel: () => void;
};

export type ReportControls = {
  notes: string;
  setNotes: (s: string) => void;
  weatherSky: string;
  setWeatherSky: (s: string) => void;
  samples: number;
  setSamples: (n: number) => void;
  onExport: () => void;
};

export function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <span>{label}</span>
      <span className="text-right text-zinc-200">{value}</span>
    </div>
  );
}

export function loteHectares(zones: Zone[]): number {
  const boundary = zones.find((z) => z.role === "boundary");
  if (boundary) return boundary.area_ha;
  const classes = zones.filter((z) => z.role === "vari_class");
  if (classes.length) return classes.reduce((a, z) => a + z.area_ha, 0);
  return zones.reduce((a, z) => a + z.area_ha, 0);
}

export function formatBytes(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes >= 1_073_741_824) return `${(bytes / 1_073_741_824).toFixed(1)} GB`;
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(0)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export function formatClock(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function weatherSummary(
  weather: { label?: string; temperature_c?: number | null; wind_kmh?: number | null } | null | undefined,
  sky?: string,
): string {
  const label = sky || weather?.label;
  if (!label && weather?.temperature_c == null) return "Sin datos";
  const bits = [label].filter(Boolean) as string[];
  if (weather?.temperature_c != null) bits.push(`${weather.temperature_c.toFixed(0)} °C`);
  if (weather?.wind_kmh != null) bits.push(`${weather.wind_kmh.toFixed(0)} km/h`);
  return bits.join(" · ");
}
