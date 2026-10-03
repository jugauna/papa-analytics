import type { Histogram, Layer, Project, Zone } from "@/lib/types";
import { Row, formatBytes, formatClock, loteHectares, weatherSummary } from "./shared";

const ART_OFFSET_MS = 3 * 60 * 60 * 1000;

/** UTC del servidor a "AAAA-MM-DDTHH:MM" en hora argentina, para el input. */
function toArtInput(iso?: string | null): string {
  if (!iso) return "";
  return new Date(new Date(iso).getTime() - ART_OFFSET_MS).toISOString().slice(0, 16);
}

/** El valor del input, leído como hora argentina. */
function fromArtInput(value: string): string | null {
  return value ? `${value}:00-03:00` : null;
}

export function InfoTab({
  project,
  layers,
  zones,
  histogram,
  canEdit,
  onFlightDate,
}: {
  project: Project;
  layers: Layer[];
  zones: Zone[];
  histogram: Histogram | null;
  canEdit: boolean;
  onFlightDate: (iso: string | null) => void;
}) {
  return (
    <div className="space-y-2 text-xs text-zinc-400">
      <Row label="Proyecto" value={project.name} />
      <Row
        label="Vuelo"
        value={
          project.flight_started_at ? new Date(project.flight_started_at).toLocaleString("es-AR") : "Sin fecha de fotos"
        }
      />
      {canEdit && (
        <form
          key={project.flight_started_at || "sin-fecha"}
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const value = String(new FormData(e.currentTarget).get("vuelo") || "");
            onFlightDate(fromArtInput(value));
          }}
        >
          <input
            name="vuelo"
            type="datetime-local"
            defaultValue={toArtInput(project.flight_started_at)}
            aria-label="Fecha y hora del vuelo (hora argentina)"
            className="min-w-0 flex-1 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs text-zinc-200"
          />
          <button className="rounded-md border border-ink-500 px-2 py-1 text-[11px]">Guardar</button>
        </form>
      )}
      {canEdit && (
        <p className="text-[11px] text-zinc-500">
          Se lee de las fotos del vuelo. Un GeoTIFF importado no las trae: cargala a mano para que el vuelo entre en la
          curva del lote y tenga clima.
        </p>
      )}
      <Row
        label="Duración"
        value={project.flight_duration_seconds ? formatClock(project.flight_duration_seconds) : "—"}
      />
      <Row
        label="Centro"
        value={
          project.flight_lat != null && project.flight_lon != null
            ? `${project.flight_lat.toFixed(5)}, ${project.flight_lon.toFixed(5)}`
            : "—"
        }
      />
      <Row label="Clima" value={weatherSummary(project.weather, project.weather_sky)} />
      <Row label="Creado" value={new Date(project.created_at).toLocaleString("es-AR")} />
      <Row label="Capas" value={String(layers.length)} />
      <Row label="Superficie" value={`${loteHectares(zones).toFixed(3)} ha`} />
      {layers.map((layer) => (
        <div key={layer.id} className="space-y-1 rounded-md border border-ink-700 p-2">
          <div className="text-zinc-200">{layer.kind}</div>
          <Row label="Píxeles" value={`${layer.width} × ${layer.height}`} />
          <Row label="GSD" value={layer.gsd_cm != null ? `${layer.gsd_cm.toFixed(2)} cm/px` : "—"} />
          <Row label="Archivo" value={formatBytes(layer.file_bytes)} />
          <Row label="CRS" value={layer.crs || "sin CRS"} />
          {layer.kind === "vari" && histogram && (
            <>
              <Row label="Media" value={histogram.mean.toFixed(3)} />
              <Row label="Media visible" value={(histogram.visible_mean ?? histogram.mean).toFixed(3)} />
              <Row label="Desvío" value={histogram.std.toFixed(3)} />
            </>
          )}
        </div>
      ))}
    </div>
  );
}
