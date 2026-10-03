import { formatElapsed, jobElapsedSeconds } from "@/lib/time";
import type { DrawTool, OdmJob } from "@/lib/types";

export function DrawToolbar({
  tool,
  setTool,
  canEdit,
}: {
  tool: DrawTool;
  setTool: (t: DrawTool) => void;
  canEdit: boolean;
}) {
  const btn = (id: DrawTool, label: string) => (
    <button
      onClick={() => setTool(id)}
      className={`rounded-md px-3 py-2 text-xs lg:px-2 lg:py-1 lg:text-[11px] ${
        tool === id ? "bg-white text-ink-900" : "text-zinc-300 hover:bg-ink-700"
      }`}
    >
      {label}
    </button>
  );
  return (
    <div className="pointer-events-auto absolute left-3 top-3 z-10 flex gap-1 rounded-lg border border-ink-600 bg-ink-800/95 p-1">
      {btn("pan", "Mover")}
      {canEdit && btn("polygon", "Área")}
      {canEdit && btn("rectangle", "Rectángulo")}
      {canEdit && btn("circle", "Círculo")}
    </div>
  );
}

/** Franjas de "procesando", vuelo listo y error, debajo del encabezado. */
export function StatusBars({
  busy,
  error,
  clearError,
  job,
  startedAt,
  clock,
}: {
  busy: string;
  error: string;
  clearError: () => void;
  job: OdmJob | null;
  startedAt: number | null;
  clock: number;
}) {
  return (
    <>
      {busy && (
        <div className="flex items-center justify-between bg-sky-950/80 px-4 py-1.5 text-xs text-sky-100">
          <span>{busy}</span>
          <span className="tabular-nums text-sky-300">
            {startedAt != null
              ? formatElapsed((clock - startedAt) / 1000)
              : job
                ? formatElapsed(jobElapsedSeconds(job, clock))
                : "Procesando en este equipo"}
          </span>
        </div>
      )}
      {!busy && job?.status === "completed" && (
        <div className="flex items-center justify-between bg-emerald-950/80 px-4 py-1.5 text-xs text-emerald-100">
          <span>{job.message || "Ortomosaico listo"}</span>
          <span className="tabular-nums">Demoró {formatElapsed(jobElapsedSeconds(job))}</span>
        </div>
      )}
      {error && (
        <div className="bg-red-950/70 px-4 py-1.5 text-xs text-red-200">
          {error}{" "}
          <button className="underline" onClick={clearError}>
            cerrar
          </button>
        </div>
      )}
    </>
  );
}

/** Lo que se ve en el mapa mientras el proyecto no tiene ortomosaico. */
export function EmptyMap({
  canEdit,
  onFlight,
  onUpload,
  onSample,
}: {
  canEdit: boolean;
  onFlight: () => void;
  onUpload: (file: File) => void;
  onSample: () => void;
}) {
  return (
    <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
      <div className="pointer-events-auto rounded-xl border border-ink-600 bg-ink-800/95 p-6 text-center">
        <p className="text-sm">
          {canEdit ? "Importá un GeoTIFF, procesá un vuelo o usá una muestra." : "Este proyecto todavía no tiene ortomosaico."}
        </p>
        {canEdit && (
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <button onClick={onFlight} className="rounded-md bg-sky-600 px-3 py-1.5 text-xs font-medium">
              Procesar vuelo
            </button>
            <label className="cursor-pointer rounded-md bg-white px-3 py-1.5 text-xs font-medium text-ink-900">
              Subir ortomosaico
              <input
                type="file"
                accept=".tif,.tiff"
                hidden
                onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0])}
              />
            </label>
            <button onClick={onSample} className="rounded-md border border-ink-500 px-3 py-1.5 text-xs">
              Mosaico de prueba
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
