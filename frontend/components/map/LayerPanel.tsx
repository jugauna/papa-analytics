"use client";

import { useEffect, useState } from "react";
import type { IncomingFolder, Layer, OdmJob, OdmStatus, Sensor } from "@/lib/types";
import { formatElapsed, jobElapsedSeconds } from "@/lib/time";

export type Overlay = { key: string; label: string; color: string; count: number; visible: boolean };

const LABELS: Record<string, string> = {
  orthomosaic: "Ortomosaico",
  multispectral: "Multiespectral (falso color)",
  dsm: "Modelo de superficie",
  vari: "VARI",
  tgi: "TGI",
  ndvi: "NDVI",
  ndre: "NDRE",
  difference: "Diferencia",
};

export function LayerPanel({
  layers,
  visible,
  setVisible,
  showIndex,
  setShowIndex,
  wantVari,
  setWantVari,
  wantTgi,
  setWantTgi,
  wantNdvi,
  setWantNdvi,
  wantNdre,
  setWantNdre,
  onGenerate,
  busy,
  onUpload,
  showFlight,
  setShowFlight,
  odm,
  incoming,
  preset,
  setPreset,
  sensor,
  setSensor,
  selectedIncoming,
  setSelectedIncoming,
  fileLabel,
  onPickFiles,
  onStartFlight,
  job,
  onCancelJob,
  canEdit = true,
  overlays = [],
  onToggleOverlay,
  satellite = true,
  onToggleSatellite,
  className = "",
}: {
  layers: Layer[];
  visible: Record<string, boolean>;
  setVisible: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  showIndex: boolean;
  setShowIndex: (v: boolean) => void;
  wantVari: boolean;
  setWantVari: (v: boolean) => void;
  wantTgi: boolean;
  setWantTgi: (v: boolean) => void;
  wantNdvi: boolean;
  setWantNdvi: (v: boolean) => void;
  wantNdre: boolean;
  setWantNdre: (v: boolean) => void;
  onGenerate: () => void;
  busy: boolean;
  onUpload: (file: File, kind: "orthomosaic" | "dsm") => void;
  showFlight: boolean;
  setShowFlight: (v: boolean) => void;
  odm: OdmStatus | null;
  incoming: IncomingFolder[];
  preset: string;
  setPreset: (v: string) => void;
  sensor: Sensor;
  setSensor: (v: Sensor) => void;
  selectedIncoming: string;
  setSelectedIncoming: (v: string) => void;
  fileLabel: string;
  onPickFiles: (files: FileList | null) => void;
  onStartFlight: () => void;
  job: OdmJob | null;
  onCancelJob: () => void;
  canEdit?: boolean;
  className?: string;
  overlays?: Overlay[];
  onToggleOverlay?: (key: string) => void;
  satellite?: boolean;
  onToggleSatellite?: () => void;
}) {
  if (showFlight) {
    const active = job && !["completed", "failed", "canceled"].includes(job.status);
    const chosenFolder = incoming.find((folder) => folder.name === selectedIncoming);
    const skipped = chosenFolder ? (sensor === "rgb" ? chosenFolder.ms : chosenFolder.rgb) : 0;
    // Surco no achica las fotos y siempre deja el DSM: "rapido" y "notebook" le dan lo mismo.
    const surco = odm?.engine === "surco";
    return (
      <aside className={`flex h-full min-h-0 w-full flex-col border-r border-ink-700 bg-ink-850 ${className}`}>
        <div className="flex items-center justify-between border-b border-ink-700 px-3 py-3">
          <span className="text-xs font-medium uppercase tracking-wide text-zinc-300">
            Procesar vuelo
          </span>
          <button onClick={() => setShowFlight(false)} className="text-zinc-500">
            ✕
          </button>
        </div>
        <div className="flex-1 space-y-3 overflow-auto p-3 text-sm">
          <div
            className={`rounded-md px-2 py-1.5 text-[11px] ${
              odm?.available ? "bg-emerald-950 text-emerald-200" : "bg-amber-950 text-amber-200"
            }`}
          >
            {odm?.available
              ? surco
                ? `Surco en la ${odm.label || "Yoga"}, en línea`
                : `Motor ${odm.label || "NodeODM"} en línea`
              : odm?.remote
                ? "Motor Yoga apagado. En la Yoga: abrí Papa Field → Configuración → Cosido para la web"
                : "NodeODM apagado. En la raíz: docker compose --profile odm up -d"}
          </div>
          <label className="block text-xs text-zinc-400">
            Calidad
            <select
              value={surco && preset === "notebook" ? "rapido" : preset}
              disabled={sensor === "ms"}
              onChange={(e) => setPreset(e.target.value)}
              className="mt-1 w-full rounded-md border border-ink-600 bg-ink-800 px-2 py-1.5 text-sm disabled:opacity-40"
            >
              {surco ? (
                <>
                  <option value="rapido">Rápido (con DSM)</option>
                  <option value="calidad">Calidad (más lento, más detalle)</option>
                </>
              ) : (
                <>
                  <option value="rapido">Rápido (sin DSM, fotos a 2048)</option>
                  <option value="notebook">Notebook (con DSM, 5 cm)</option>
                  <option value="calidad">Calidad (más lento)</option>
                </>
              )}
            </select>
          </label>
          <label className="block text-xs text-zinc-400">
            Fotos a coser
            <select
              value={sensor}
              onChange={(e) => setSensor(e.target.value as Sensor)}
              className="mt-1 w-full rounded-md border border-ink-600 bg-ink-800 px-2 py-1.5 text-sm"
            >
              <option value="rgb">RGB (cámara común)</option>
              <option value="ms">Multiespectral (bandas G, R, RE, NIR)</option>
            </select>
          </label>
          {sensor === "ms" && (
            <p className="rounded-md bg-ink-800 px-2 py-1.5 text-[11px] text-zinc-400">
              Se cosen las bandas sin achicar y con calibración por el sensor de sol. La calidad no se elige.
              El ortomosaico RGB del proyecto no se toca.
            </p>
          )}
          <label className="block cursor-pointer rounded-md border border-dashed border-ink-600 px-2 py-3 text-center text-xs hover:border-zinc-400">
            {fileLabel || "JPEG del vuelo (varias) o ZIP"}
            <input
              type="file"
              accept=".jpg,.jpeg,.tif,.tiff,.png,.zip"
              multiple
              hidden
              onChange={(e) => onPickFiles(e.target.files)}
            />
          </label>
          <label className="block cursor-pointer text-center text-[11px] text-zinc-500 hover:text-zinc-300">
            o un ZIP
            <input
              type="file"
              accept=".zip"
              hidden
              onChange={(e) => onPickFiles(e.target.files)}
            />
          </label>
          {incoming.length > 0 && (
            <label className="block text-xs text-zinc-400">
              Carpeta del Depósito
              <select
                value={selectedIncoming}
                onChange={(e) => setSelectedIncoming(e.target.value)}
                className="mt-1 w-full rounded-md border border-ink-600 bg-ink-800 px-2 py-1.5 text-sm"
              >
                <option value="">—</option>
                {incoming.map((folder) => (
                  <option key={folder.name} value={folder.name}>
                    {folder.name} (
                    {folder.ms > 0 ? `${folder.rgb} RGB · ${folder.ms} multiespectrales` : `${folder.images} fotos`})
                  </option>
                ))}
              </select>
            </label>
          )}
          {chosenFolder && skipped > 0 && (
            <p className="rounded-md bg-ink-800 px-2 py-1.5 text-[11px] text-zinc-400">
              {sensor === "rgb"
                ? `Se cosen solo las ${chosenFolder.rgb} fotos RGB. Las ${chosenFolder.ms} multiespectrales se dejan para el NDVI.`
                : `Se cosen solo las ${chosenFolder.ms} multiespectrales. Las ${chosenFolder.rgb} RGB se dejan.`}
            </p>
          )}
          {job && (
            <div className="rounded-md border border-ink-600 p-2 text-xs">
              <div className="mb-1 flex justify-between text-zinc-300">
                <span>{job.status}</span>
                <span>{Math.round(job.progress)}%</span>
              </div>
              <div className="mb-2 h-1.5 overflow-hidden rounded bg-ink-900">
                <div className="h-full bg-sky-500" style={{ width: `${Math.min(100, job.progress)}%` }} />
              </div>
              <JobElapsed job={job} />
              <p className="max-h-28 overflow-auto whitespace-pre-wrap text-zinc-400">
                {job.message || `${job.image_count} fotos`}
              </p>
            </div>
          )}
          <p className="text-[11px] leading-relaxed text-zinc-500">
            {odm?.remote
              ? "La cosida corre en la Yoga (32 GB). El mosaico queda en el tera y el analista lo ve en esta web."
              : "En esta Slim: enchufada, Docker con ~24 GB de RAM. 200–700 fotos. La Radeon no acelera (va por CPU)."}
          </p>
        </div>
        <div className="space-y-2 p-3">
          {active ? (
            <button onClick={onCancelJob} className="w-full rounded-md border border-ink-500 py-2 text-sm">
              Cancelar
            </button>
          ) : (
            <button
              disabled={busy || !odm?.available}
              onClick={onStartFlight}
              className="w-full rounded-md bg-sky-600 py-2 text-sm font-medium disabled:opacity-40"
            >
              Generar ortomosaico
            </button>
          )}
        </div>
      </aside>
    );
  }

  if (showIndex) {
    return (
      <aside className={`flex h-full min-h-0 w-full flex-col border-r border-ink-700 bg-ink-850 ${className}`}>
        <div className="flex items-center justify-between border-b border-ink-700 px-3 py-3">
          <span className="text-xs font-medium uppercase tracking-wide text-zinc-300">
            Generador de índice
          </span>
          <button onClick={() => setShowIndex(false)} className="text-zinc-500">
            ✕
          </button>
        </div>
        <div className="space-y-4 p-3 text-sm">
          <label className="block text-xs text-zinc-400">
            Cultivo
            <select className="mt-1 w-full rounded-md border border-ink-600 bg-ink-800 px-2 py-1.5 text-sm">
              <option>Papa</option>
            </select>
          </label>
          <div className="space-y-2">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={wantVari} onChange={(e) => setWantVari(e.target.checked)} />
              VARI
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={wantTgi} onChange={(e) => setWantTgi(e.target.checked)} />
              TGI
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={wantNdvi}
                disabled={!layers.some((layer) => layer.kind === "multispectral")}
                onChange={(e) => setWantNdvi(e.target.checked)}
              />
              NDVI
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={wantNdre}
                disabled={!layers.some((layer) => layer.kind === "multispectral")}
                onChange={(e) => setWantNdre(e.target.checked)}
              />
              NDRE
            </label>
          </div>
          <p className="text-[11px] leading-relaxed text-zinc-500">
            VARI y TGI salen del RGB. NDVI = (NIR − R) / (NIR + R) y NDRE = (NIR − RE) / (NIR + RE) salen del
            multiespectral. Sin esa capa, NDVI y NDRE quedan apagados.
          </p>
        </div>
        <div className="mt-auto p-3">
          <button
            disabled={busy || (!wantVari && !wantTgi && !wantNdvi && !wantNdre)}
            onClick={onGenerate}
            className="w-full rounded-md bg-sky-600 py-2 text-sm font-medium disabled:opacity-40"
          >
            Generar
          </button>
        </div>
      </aside>
    );
  }

  return (
    <aside className={`flex h-full min-h-0 w-full flex-col border-r border-ink-700 bg-ink-850 ${className}`}>
      <div className="border-b border-ink-700 px-3 py-3 text-xs font-medium uppercase tracking-wide text-zinc-400">
        Capas
      </div>
      <div className="flex-1 space-y-1 overflow-auto p-2">
        {layers.length === 0 && (
          <p className="px-2 py-3 text-xs text-zinc-500">Todavía no hay capas.</p>
        )}
        {layers.map((layer) => (
          <label
            key={layer.id}
            className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-ink-800"
          >
            <input
              type="checkbox"
              checked={Boolean(visible[layer.kind])}
              onChange={(e) =>
                setVisible((v) => ({
                  ...v,
                  [layer.kind]: e.target.checked,
                }))
              }
            />
            <span
              className="h-2.5 w-2.5 rounded-sm"
              style={{
                background:
                  layer.kind === "vari" || layer.kind === "tgi" || layer.kind === "ndvi" || layer.kind === "ndre"
                    ? "linear-gradient(90deg,#ef4444,#eab308,#22c55e)"
                    : layer.kind === "dsm"
                      ? "#22d3ee"
                      : layer.kind === "multispectral"
                        ? "#dc2626"
                        : "#a1a1aa",
              }}
            />
            {LABELS[layer.kind] || layer.kind}
          </label>
        ))}
        {overlays.some((item) => item.count > 0) && (
          <>
            <div className="px-2 pb-1 pt-3 text-[11px] uppercase tracking-wide text-zinc-500">Lote y zonas</div>
            {overlays
              .filter((item) => item.count > 0)
              .map((item) => (
                <label
                  key={item.key}
                  className="flex items-center gap-2 rounded-md px-2 py-1.5 text-sm hover:bg-ink-800"
                >
                  <input type="checkbox" checked={item.visible} onChange={() => onToggleOverlay?.(item.key)} />
                  <span className="h-2.5 w-2.5 rounded-sm border border-zinc-500" style={{ background: item.color }} />
                  {item.label}
                  <span className="ml-auto text-[11px] tabular-nums text-zinc-500">{item.count}</span>
                </label>
              ))}
          </>
        )}
        {onToggleSatellite && (
          <label className="mt-2 flex items-center gap-2 rounded-md px-2 py-1.5 text-xs text-zinc-400 hover:bg-ink-800">
            <input type="checkbox" checked={satellite} onChange={onToggleSatellite} />
            Mapa base satelital
          </label>
        )}
      </div>
      <div className="space-y-2 border-t border-ink-700 p-3">
        {canEdit && (
        <>
        <button
          onClick={() => setShowFlight(true)}
          className="w-full rounded-md border border-ink-600 py-1.5 text-xs hover:border-zinc-400"
        >
          Procesar vuelo (fotos)
        </button>
        <button
          onClick={() => setShowIndex(true)}
          className="w-full rounded-md border border-ink-600 py-1.5 text-xs hover:border-zinc-400"
        >
          Generador de índice
        </button>
        <label className="block cursor-pointer rounded-md border border-ink-600 py-1.5 text-center text-xs hover:border-zinc-400">
          Importar ortomosaico
          <input
            type="file"
            accept=".tif,.tiff"
            hidden
            onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0], "orthomosaic")}
          />
        </label>
        <label className="block cursor-pointer rounded-md border border-ink-600 py-1.5 text-center text-xs hover:border-zinc-400">
          Importar DSM
          <input
            type="file"
            accept=".tif,.tiff"
            hidden
            onChange={(e) => e.target.files?.[0] && onUpload(e.target.files[0], "dsm")}
          />
        </label>
        </>
        )}
      </div>
    </aside>
  );
}

function JobElapsed({ job }: { job: OdmJob }) {
  const terminal = ["completed", "failed", "canceled"].includes(job.status);
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (terminal) return;
    const id = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [terminal, job.id]);

  const clock = formatElapsed(jobElapsedSeconds(job, now));
  const label =
    job.status === "completed"
      ? `Demoró ${clock}`
      : job.status === "failed"
        ? `Falló a los ${clock}`
        : job.status === "canceled"
          ? `Cancelado a los ${clock}`
          : clock;

  return <p className="mb-1 font-medium tabular-nums text-zinc-200">{label}</p>;
}
