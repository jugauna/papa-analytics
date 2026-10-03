import type { Layer } from "@/lib/types";
import { INDEX_LABELS, type ViewControls, type ZoneControls } from "./shared";

const ZONE_HELP: Record<string, string> = {
  vari: "Suelo por debajo de 0,02. El resto del lote se parte en tercios: débil, media y vigorosa.",
  tgi: "El suelo es el cuarto más bajo de este lote. El resto se parte en tercios. No usa la tabla de NDVI.",
  ndvi: "Suelo por debajo de 0,2. El resto del lote se parte en tercios. La tabla de referencia no define estos cortes.",
  ndre: "El suelo es el cuarto más bajo de este lote. El resto se parte en tercios. El NDRE no usa la tabla de NDVI.",
};

const COLORMAPS = [
  { id: "rdylgn", label: "Rojo-verde" },
  { id: "spectral", label: "Espectral" },
  { id: "viridis", label: "Viridis" },
  { id: "gray", label: "Gris" },
];

const READINGS = [
  ["barbecho", "Malezas en barbecho"],
  ["pastizal", "Malezas en pastizal"],
  ["papa", "Papa: emergencia y lomos"],
] as const;

export function VisualTab({
  layers,
  view,
  zones,
  canEdit,
  busy,
}: {
  layers: Layer[];
  view: ViewControls;
  zones: ZoneControls;
  canEdit: boolean;
  busy: boolean;
}) {
  const vari = layers.find((l) => l.kind === "vari");
  const hasIndex = layers.some((layer) => layer.kind in INDEX_LABELS);
  const zoneKind = view.zoneKind && layers.some((layer) => layer.kind === view.zoneKind) ? view.zoneKind : null;
  const zoneLabel = zoneKind ? INDEX_LABELS[zoneKind] : "";
  const maxCount = Math.max(1, ...(view.histogram?.counts ?? [1]));

  return (
    <div className="space-y-4">
      <div>
        <div className="mb-1 flex items-center justify-between text-[11px] uppercase text-zinc-500">
          <span>Opacidad</span>
          <span className="tabular-nums text-zinc-200">{Math.round(view.opacity * 100)}%</span>
        </div>
        <input
          type="range"
          min={0.15}
          max={1}
          step={0.05}
          value={view.opacity}
          onChange={(e) => view.setOpacity(Number(e.target.value))}
          className="w-full"
        />
      </div>

      {hasIndex && canEdit && (
        <div>
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">
            {zoneLabel ? `Zonas ${zoneLabel}` : "Zonas"}
          </div>
          <button
            onClick={zones.onAutoZones}
            disabled={busy || !zoneKind}
            className="mt-2 w-full rounded-md bg-sky-600 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            {zoneLabel ? `Generar zonas ${zoneLabel}` : "Generar zonas"}
          </button>
          <p className="mt-1 text-[11px] text-zinc-500">
            {zoneKind
              ? ZONE_HELP[zoneKind]
              : "Prendé VARI, TGI, NDVI o NDRE en Capas. Si hay varios, se usa el último que prendiste."}{" "}
            Si hay lote, recorta el análisis.
          </p>
          <button
            onClick={zones.onDetectLote}
            disabled={busy || !zoneKind}
            className="mt-2 w-full rounded-md border border-ink-500 py-1.5 text-xs disabled:opacity-50"
          >
            Detectar lote
          </button>
          {vari && (
            <>
              <div className="mt-3 text-[11px] uppercase text-zinc-500">Lecturas VARI</div>
              <div className="mt-1 grid grid-cols-1 gap-1">
                {READINGS.map(([id, label]) => (
                  <button
                    key={id}
                    onClick={() => zones.onReading(id)}
                    disabled={busy}
                    className="rounded-md border border-ink-600 px-2 py-1.5 text-left text-[11px] text-zinc-300 hover:border-zinc-400 disabled:opacity-50"
                  >
                    {label}
                  </button>
                ))}
              </div>
              <p className="mt-1 text-[11px] text-zinc-500">
                Estas lecturas usan solo VARI, en hectáreas. No separan maleza de papa.
              </p>
            </>
          )}
        </div>
      )}
      {zoneKind ? (
        <>
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Índice {zoneLabel}</div>
          <div>
            <div className="mb-2 text-[11px] uppercase text-zinc-500">Paleta</div>
            <div className="grid grid-cols-2 gap-2">
              {COLORMAPS.map((item) => (
                <button
                  key={item.id}
                  onClick={() => view.setColormap(item.id)}
                  className={`rounded-md border px-2 py-1 text-[11px] ${
                    view.colormap === item.id ? "border-white text-white" : "border-ink-600 text-zinc-400"
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>
          <label className="flex items-center gap-2 text-xs text-zinc-300">
            <input type="checkbox" checked={view.equalize} onChange={(e) => view.setEqualize(e.target.checked)} />
            Ecualización del histograma
          </label>
          <div>
            <div className="mb-1 text-[11px] uppercase text-zinc-500">Valores fuera de rango</div>
            <div className="flex gap-3 text-xs">
              <label className="flex items-center gap-1">
                <input type="radio" checked={!view.solid} onChange={() => view.setSolid(false)} />
                Transparente
              </label>
              <label className="flex items-center gap-1">
                <input type="radio" checked={view.solid} onChange={() => view.setSolid(true)} />
                Sólido
              </label>
            </div>
          </div>
          {view.histogram && (
            <div>
              <div className="mb-1 text-[11px] uppercase text-zinc-500">Histograma</div>
              <div className="flex h-16 items-end gap-px rounded-md bg-ink-900 p-1">
                {view.histogram.counts.map((c, i) => (
                  <div
                    key={i}
                    className="hist-bar flex-1"
                    style={{ height: `${Math.max(4, (c / maxCount) * 100)}%` }}
                  />
                ))}
              </div>
              <div className="mt-2 space-y-1">
                <label className="flex items-center justify-between text-[11px] text-zinc-400">
                  Mín {view.variRange[0].toFixed(3)}
                  <input
                    type="range"
                    min={-1}
                    max={1}
                    step={0.01}
                    value={view.variRange[0]}
                    onChange={(e) =>
                      view.setVariRange([
                        Math.min(Number(e.target.value), view.variRange[1] - 0.01),
                        view.variRange[1],
                      ])
                    }
                  />
                </label>
                <label className="flex items-center justify-between text-[11px] text-zinc-400">
                  Máx {view.variRange[1].toFixed(3)}
                  <input
                    type="range"
                    min={-1}
                    max={1}
                    step={0.01}
                    value={view.variRange[1]}
                    onChange={(e) =>
                      view.setVariRange([
                        view.variRange[0],
                        Math.max(Number(e.target.value), view.variRange[0] + 0.01),
                      ])
                    }
                  />
                </label>
              </div>
              <p className="mt-2 text-[11px] text-zinc-500">
                Media {view.histogram.mean.toFixed(3)} · Desvío {view.histogram.std.toFixed(3)}
                {view.histogram.visible_mean != null ? ` · visible ${view.histogram.visible_mean.toFixed(3)}` : ""}
                {view.histogram.clipped ? " · recortado al lote" : ""}
              </p>
            </div>
          )}
        </>
      ) : (
        <p className="text-xs text-zinc-500">Prendé VARI, TGI, NDVI o NDRE en Capas para ver paleta e histograma.</p>
      )}
    </div>
  );
}
