"use client";

import type { ReactNode } from "react";
import type { Histogram, Layer, Project, Zone, ZoneStats } from "@/lib/types";

type Tab = "visual" | "anotaciones" | "info" | "reporte" | "cultivo";

const INDEX_LABELS: Record<string, string> = {
  vari: "VARI",
  tgi: "TGI",
  ndvi: "NDVI",
  ndre: "NDRE",
};

const ZONE_HELP: Record<string, string> = {
  vari: "Suelo por debajo de 0,02. El resto del lote se parte en tercios: débil, media y vigorosa.",
  tgi: "El suelo es el cuarto más bajo de este lote. El resto se parte en tercios. No usa la tabla de NDVI.",
  ndvi: "Suelo por debajo de 0,2. El resto del lote se parte en tercios. La tabla de referencia no define estos cortes.",
  ndre: "El suelo es el cuarto más bajo de este lote. El resto se parte en tercios. El NDRE no usa la tabla de NDVI.",
};

function ReferenceTable({ rows }: { rows: Array<[string, string]> }) {
  return (
    <table className="w-full text-left">
      <tbody>
        {rows.map(([range, meaning]) => (
          <tr key={range} className="align-top">
            <td className="whitespace-nowrap pr-2 text-zinc-300">{range}</td>
            <td>{meaning}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function IndexReferences({ layers }: { layers: { kind: string }[] }) {
  const has = (kind: string) => layers.some((layer) => layer.kind === kind);
  if (!has("vari") && !has("ndvi") && !has("ndre")) return null;
  return (
    <div className="space-y-4 border-t border-ink-700 pt-3 text-[11px] leading-relaxed text-zinc-400">
      {has("vari") && (
        <div className="space-y-2">
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">
            Referencia VARI, no es una regla
          </div>
          <ReferenceTable
            rows={[
              ["Suelo", "Por debajo de 0,02"],
              ["Débil", "Tercio bajo de la vegetación de este lote"],
              ["Media", "Tercio medio de este lote"],
              ["Vigorosa", "Tercio alto de este lote"],
              ["Barbecho", "Suelo y maleza"],
              ["Pastizal", "Suelo, cubierta rala y cubierta densa"],
              ["Papa", "Suelo, emergencia y lomos"],
            ]}
          />
          <p>Los tercios cambian con el lote. El VARI no usa la tabla de NDVI y no separa maleza de papa.</p>
        </div>
      )}
      {(has("ndvi") || has("ndre")) && (
        <div className="space-y-2">
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">
            Referencia NDVI, no es una regla
          </div>
          {has("ndvi") && (
            <ReferenceTable
              rows={[
                ["−1 a 0", "Agua, nubes, sombras fuertes"],
                ["0 a 0,15", "Suelo desnudo, caminos, rastrojo"],
                ["0,15 a 0,3", "Vegetación rala o recién emergida"],
                ["0,3 a 0,5", "Vegetación moderada o con estrés"],
                ["0,5 a 0,7", "Cultivo en buen estado, sin cerrar"],
                ["0,7 a 0,9", "Cultivo denso y sano"],
              ]}
            />
          )}
          <p>
            En emergencia un lote bueno da 0,2–0,4. Con el surco cerrado, 0,8–0,9. Al final del ciclo el NDVI baja
            porque la planta se seca. Un 0,4 es excelente en emergencia y malo a mitad del ciclo. Menos de 0,2 suele
            ser suelo.
          </p>
          {has("ndre") && <p>El NDRE no usa esta tabla. En cultivo sano suele estar entre 0,2 y 0,6.</p>}
        </div>
      )}
    </div>
  );
}

const COLORMAPS = [
  { id: "rdylgn", label: "Rojo-verde" },
  { id: "spectral", label: "Espectral" },
  { id: "viridis", label: "Viridis" },
  { id: "gray", label: "Gris" },
];

export function Inspector(props: {
  tab: Tab;
  setTab: (t: Tab) => void;
  project: Project;
  layers: Layer[];
  zones: Zone[];
  selectedZoneId: string | null;
  setSelectedZoneId: (id: string | null) => void;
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
  stats: Record<string, ZoneStats>;
  onDeleteZone: (id: string) => void;
  notes: string;
  setNotes: (s: string) => void;
  onExport: () => void;
  draftGeom: GeoJSON.Polygon | null;
  draftName: string;
  setDraftName: (s: string) => void;
  draftColor: string;
  setDraftColor: (s: string) => void;
  draftDesc: string;
  setDraftDesc: (s: string) => void;
  draftArea: number;
  onSaveDraft: () => void;
  onSaveLote?: () => void;
  onCancelDraft: () => void;
  draftRadius?: number;
  weatherSky: string;
  setWeatherSky: (s: string) => void;
  reportSamples: number;
  setReportSamples: (n: number) => void;
  onAutoZones?: () => void;
  zoneKind?: "vari" | "tgi" | "ndvi" | "ndre" | null;
  onDetectLote?: () => void;
  onReading?: (recipe: "barbecho" | "pastizal" | "papa") => void;
  onImportLote?: (file: File) => void;
  onExportZones?: () => void;
  onPromoteBoundary?: (id: string) => void;
  cultivoPanel?: ReactNode;
  autoBusy?: boolean;
  canEdit?: boolean;
  className?: string;
}) {
  const canEdit = props.canEdit !== false;
  const vari = props.layers.find((l) => l.kind === "vari");
  const hasIndex = props.layers.some((layer) => layer.kind in INDEX_LABELS);
  const zoneKind = props.zoneKind && props.layers.some((layer) => layer.kind === props.zoneKind) ? props.zoneKind : null;
  const zoneLabel = zoneKind ? INDEX_LABELS[zoneKind] : "";
  const maxCount = Math.max(1, ...(props.histogram?.counts ?? [1]));

  return (
    <aside className={`flex h-full min-h-0 w-full flex-col border-l border-ink-700 bg-ink-850 ${props.className || ""}`}>
      <div className="flex border-b border-ink-700 text-[11px] uppercase tracking-wide">
        {(
          [
            ["visual", "Visual"],
            ["anotaciones", "Anotaciones"],
            ["info", "Info"],
            ["cultivo", "Cultivo"],
            ["reporte", "Informe"],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            onClick={() => props.setTab(id)}
            className={`flex-1 py-2.5 ${
              props.tab === id ? "border-b-2 border-white text-white" : "text-zinc-500"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-auto p-3 text-sm">
        {props.tab === "visual" && (
          <div className="space-y-4">
            <div>
              <div className="mb-1 flex items-center justify-between text-[11px] uppercase text-zinc-500">
                <span>Opacidad</span>
                <span className="tabular-nums text-zinc-200">{Math.round(props.opacity * 100)}%</span>
              </div>
              <input
                type="range"
                min={0.15}
                max={1}
                step={0.05}
                value={props.opacity}
                onChange={(e) => props.setOpacity(Number(e.target.value))}
                className="w-full"
              />
            </div>

            {hasIndex && canEdit && (
              <div>
                <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">
                  {zoneLabel ? `Zonas ${zoneLabel}` : "Zonas"}
                </div>
                <button
                  onClick={props.onAutoZones}
                  disabled={props.autoBusy || !zoneKind}
                  className="mt-2 w-full rounded-md bg-sky-600 py-1.5 text-xs font-medium text-white disabled:opacity-50"
                >
                  {zoneLabel ? `Generar zonas ${zoneLabel}` : "Generar zonas"}
                </button>
                <p className="mt-1 text-[11px] text-zinc-500">
                  {zoneKind
                    ? ZONE_HELP[zoneKind]
                    : "Prendé VARI, TGI, NDVI o NDRE en Capas. Si hay varios, se usa el último que prendiste."}
                  {" "}Si hay lote, recorta el análisis.
                </p>
                <button
                  onClick={props.onDetectLote}
                  disabled={props.autoBusy || !zoneKind}
                  className="mt-2 w-full rounded-md border border-ink-500 py-1.5 text-xs disabled:opacity-50"
                >
                  Detectar lote
                </button>
                {vari && (
                  <>
                    <div className="mt-3 text-[11px] uppercase text-zinc-500">Lecturas VARI</div>
                    <div className="mt-1 grid grid-cols-1 gap-1">
                      {(
                        [
                          ["barbecho", "Malezas en barbecho"],
                          ["pastizal", "Malezas en pastizal"],
                          ["papa", "Papa: emergencia y lomos"],
                        ] as const
                      ).map(([id, label]) => (
                        <button
                          key={id}
                          onClick={() => props.onReading?.(id)}
                          disabled={props.autoBusy}
                          className="rounded-md border border-ink-600 py-1.5 text-left px-2 text-[11px] text-zinc-300 hover:border-zinc-400 disabled:opacity-50"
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
                <div>
                  <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">
                    Índice {zoneLabel}
                  </div>
                </div>
                <div>
                  <div className="mb-2 text-[11px] uppercase text-zinc-500">Paleta</div>
                  <div className="grid grid-cols-2 gap-2">
                    {COLORMAPS.map((item) => (
                      <button
                        key={item.id}
                        onClick={() => props.setColormap(item.id)}
                        className={`rounded-md border px-2 py-1 text-[11px] ${
                          props.colormap === item.id
                            ? "border-white text-white"
                            : "border-ink-600 text-zinc-400"
                        }`}
                      >
                        {item.label}
                      </button>
                    ))}
                  </div>
                </div>
                <label className="flex items-center gap-2 text-xs text-zinc-300">
                  <input
                    type="checkbox"
                    checked={props.equalize}
                    onChange={(e) => props.setEqualize(e.target.checked)}
                  />
                  Ecualización del histograma
                </label>
                <div>
                  <div className="mb-1 text-[11px] uppercase text-zinc-500">Valores fuera de rango</div>
                  <div className="flex gap-3 text-xs">
                    <label className="flex items-center gap-1">
                      <input
                        type="radio"
                        checked={!props.solid}
                        onChange={() => props.setSolid(false)}
                      />
                      Transparente
                    </label>
                    <label className="flex items-center gap-1">
                      <input type="radio" checked={props.solid} onChange={() => props.setSolid(true)} />
                      Sólido
                    </label>
                  </div>
                </div>
                {props.histogram && (
                  <div>
                    <div className="mb-1 text-[11px] uppercase text-zinc-500">Histograma</div>
                    <div className="flex h-16 items-end gap-px rounded-md bg-ink-900 p-1">
                      {props.histogram.counts.map((c, i) => (
                        <div
                          key={i}
                          className="hist-bar flex-1"
                          style={{ height: `${Math.max(4, (c / maxCount) * 100)}%` }}
                        />
                      ))}
                    </div>
                    <div className="mt-2 space-y-1">
                      <label className="flex items-center justify-between text-[11px] text-zinc-400">
                        Mín {props.variRange[0].toFixed(3)}
                        <input
                          type="range"
                          min={-1}
                          max={1}
                          step={0.01}
                          value={props.variRange[0]}
                          onChange={(e) =>
                            props.setVariRange([
                              Math.min(Number(e.target.value), props.variRange[1] - 0.01),
                              props.variRange[1],
                            ])
                          }
                        />
                      </label>
                      <label className="flex items-center justify-between text-[11px] text-zinc-400">
                        Máx {props.variRange[1].toFixed(3)}
                        <input
                          type="range"
                          min={-1}
                          max={1}
                          step={0.01}
                          value={props.variRange[1]}
                          onChange={(e) =>
                            props.setVariRange([
                              props.variRange[0],
                              Math.max(Number(e.target.value), props.variRange[0] + 0.01),
                            ])
                          }
                        />
                      </label>
                    </div>
                    <p className="mt-2 text-[11px] text-zinc-500">
                      Media {props.histogram.mean.toFixed(3)} · Desvío {props.histogram.std.toFixed(3)}
                      {props.histogram.visible_mean != null
                        ? ` · visible ${props.histogram.visible_mean.toFixed(3)}`
                        : ""}
                      {props.histogram.clipped ? " · recortado al lote" : ""}
                    </p>
                  </div>
                )}
              </>
            ) : (
              <p className="text-xs text-zinc-500">
                Prendé VARI, TGI, NDVI o NDRE en Capas para ver paleta e histograma.
              </p>
            )}
          </div>
        )}

        {props.tab === "anotaciones" && (
          <div className="space-y-3">
            {canEdit && props.draftGeom && (
              <div className="rounded-lg border border-pink-500/40 bg-ink-800 p-3">
                <div className="mb-2 text-xs font-medium">Nueva área</div>
                <input
                  value={props.draftName}
                  onChange={(e) => props.setDraftName(e.target.value)}
                  className="mb-2 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-sm"
                />
                <div className="mb-2 text-xs text-zinc-400">
                  {(props.draftArea / 10000).toFixed(3)} ha · {props.draftArea.toFixed(0)} m²
                  {props.draftRadius ? ` · radio ${props.draftRadius.toFixed(1)} m` : ""}
                </div>
                <input
                  type="color"
                  value={props.draftColor}
                  onChange={(e) => props.setDraftColor(e.target.value)}
                  className="mb-2 h-8 w-full bg-transparent"
                />
                <textarea
                  value={props.draftDesc}
                  onChange={(e) => props.setDraftDesc(e.target.value)}
                  placeholder="Descripción"
                  className="mb-2 h-16 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
                />
                <div className="flex flex-col gap-2">
                  <div className="flex gap-2">
                    <button
                      onClick={props.onSaveLote}
                      className="flex-1 rounded-md bg-white py-1.5 text-xs font-medium text-ink-900"
                    >
                      Guardar lote
                    </button>
                    <button
                      onClick={props.onSaveDraft}
                      className="flex-1 rounded-md bg-sky-600 py-1.5 text-xs"
                    >
                      Anotación
                    </button>
                  </div>
                  <button onClick={props.onCancelDraft} className="text-xs text-zinc-400">
                    Descartar
                  </button>
                </div>
              </div>
            )}
            <div className="flex gap-2">
              {canEdit && (
              <label className="flex-1 cursor-pointer rounded-md border border-ink-600 py-1.5 text-center text-[11px] text-zinc-300 hover:border-zinc-400">
                Importar lote
                <input
                  type="file"
                  accept=".geojson,.json,.kml"
                  hidden
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (file) props.onImportLote?.(file);
                    e.target.value = "";
                  }}
                />
              </label>
              )}
              <button
                onClick={props.onExportZones}
                className="flex-1 rounded-md border border-ink-600 py-1.5 text-[11px] text-zinc-300 hover:border-zinc-400"
              >
                Exportar GeoJSON
              </button>
            </div>
            {(["boundary", "exclusion", "vari_class", "still_green", "annotation"] as const).map((role) => {
              const items = props.zones.filter((z) => (z.role || "annotation") === role);
              if (!items.length) return null;
              const title =
                role === "boundary"
                  ? "Lote"
                  : role === "exclusion"
                    ? "Exclusiones"
                    : role === "vari_class"
                      ? "Zonas"
                      : role === "still_green"
                        ? "Sigue verde"
                        : "Anotaciones";
              return (
                <div key={role} className="space-y-2">
                  <div className="text-[11px] uppercase tracking-wide text-zinc-500">{title}</div>
                  {items.map((zone) => {
                    const s = props.stats[zone.id];
                    return (
                      <button
                        key={zone.id}
                        onClick={() => props.setSelectedZoneId(zone.id)}
                        className={`w-full rounded-lg border p-3 text-left ${
                          props.selectedZoneId === zone.id
                            ? "border-pink-400"
                            : "border-ink-600 hover:border-ink-500"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="flex items-center gap-2 text-sm">
                            <span className="h-2.5 w-2.5 rounded-sm" style={{ background: zone.color }} />
                            {zone.name}
                          </span>
                          {canEdit && (
                          <span
                            onClick={(e) => {
                              e.stopPropagation();
                              props.onDeleteZone(zone.id);
                            }}
                            className="text-[11px] text-zinc-500 hover:text-red-300"
                          >
                            Eliminar
                          </span>
                          )}
                        </div>
                        <div className="mt-1 text-[11px] text-zinc-400">
                          {zone.area_ha.toFixed(3)} ha
                          {zone.description ? ` · ${zone.description}` : ""}
                        </div>
                        {s && (
                          <div className="mt-1 text-[11px] text-zinc-500">
                            {INDEX_LABELS[s.layer_kind] || "Índice"} medio {s.mean?.toFixed(3) ?? "—"}
                          </div>
                        )}
                        {canEdit && role === "annotation" && (
                          <span
                            onClick={(e) => {
                              e.stopPropagation();
                              props.onPromoteBoundary?.(zone.id);
                            }}
                            className="mt-2 inline-block text-[11px] text-sky-400 hover:text-sky-200"
                          >
                            Usar como lote
                          </span>
                        )}
                      </button>
                    );
                  })}
                </div>
              );
            })}
            {!props.zones.length && !props.draftGeom && (
              <p className="text-xs text-zinc-500">
                Dibujá el lote (Área + Guardar lote) o importá GeoJSON/KML. Después generá zonas del índice prendido.
              </p>
            )}
            <IndexReferences layers={props.layers} />
          </div>
        )}

        {props.tab === "info" && (
          <div className="space-y-2 text-xs text-zinc-400">
            <Row label="Proyecto" value={props.project.name} />
            <Row
              label="Vuelo"
              value={
                props.project.flight_started_at
                  ? new Date(props.project.flight_started_at).toLocaleString("es-AR")
                  : "Sin fecha de fotos"
              }
            />
            <Row
              label="Duración"
              value={
                props.project.flight_duration_seconds
                  ? formatClock(props.project.flight_duration_seconds)
                  : "—"
              }
            />
            <Row
              label="Centro"
              value={
                props.project.flight_lat != null && props.project.flight_lon != null
                  ? `${props.project.flight_lat.toFixed(5)}, ${props.project.flight_lon.toFixed(5)}`
                  : "—"
              }
            />
            <Row
              label="Clima"
              value={weatherSummary(props.project.weather, props.project.weather_sky)}
            />
            <Row
              label="Creado"
              value={new Date(props.project.created_at).toLocaleString("es-AR")}
            />
            <Row label="Capas" value={String(props.layers.length)} />
            <Row
              label="Superficie"
              value={`${loteHectares(props.zones).toFixed(3)} ha`}
            />
            {props.layers.map((layer) => (
              <div key={layer.id} className="rounded-md border border-ink-700 p-2 space-y-1">
                <div className="text-zinc-200">{layer.kind}</div>
                <Row label="Píxeles" value={`${layer.width} × ${layer.height}`} />
                <Row label="GSD" value={layer.gsd_cm != null ? `${layer.gsd_cm.toFixed(2)} cm/px` : "—"} />
                <Row label="Archivo" value={formatBytes(layer.file_bytes)} />
                <Row label="CRS" value={layer.crs || "sin CRS"} />
                {layer.kind === "vari" && props.histogram && (
                  <>
                    <Row label="Media" value={props.histogram.mean.toFixed(3)} />
                    <Row
                      label="Media visible"
                      value={(props.histogram.visible_mean ?? props.histogram.mean).toFixed(3)}
                    />
                    <Row label="Desvío" value={props.histogram.std.toFixed(3)} />
                  </>
                )}
              </div>
            ))}
          </div>
        )}

        {props.tab === "cultivo" && props.cultivoPanel}

        {props.tab === "reporte" && (
          <div className="space-y-3">
            <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">
              Informe en PDF
            </div>
            <div className="rounded-md border border-ink-700 p-2 text-[11px] text-zinc-400">
              <div>
                Vuelo{" "}
                <span className="text-zinc-200">
                  {props.project.flight_started_at
                    ? new Date(props.project.flight_started_at).toLocaleString("es-AR")
                    : "se lee de las fotos"}
                </span>
              </div>
              <div className="mt-1">
                Clima{" "}
                <span className="text-zinc-200">
                  {weatherSummary(props.project.weather, props.weatherSky || props.project.weather_sky)}
                </span>
              </div>
            </div>
            <label className="block text-[11px] uppercase text-zinc-500">
              Cielo (opcional)
              <select
                value={props.weatherSky}
                onChange={(e) => props.setWeatherSky(e.target.value)}
                className="mt-1 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1.5 text-xs text-zinc-200"
              >
                <option value="">Automático (Open-Meteo)</option>
                <option value="Despejado">Despejado</option>
                <option value="Parcialmente nublado">Parcialmente nublado</option>
                <option value="Nublado">Nublado</option>
                <option value="Lluvia">Lluvia</option>
                <option value="Ventoso">Ventoso</option>
              </select>
            </label>
            <label className="block text-[11px] uppercase text-zinc-500">
              Puntos de muestreo
              <select
                value={props.reportSamples}
                onChange={(e) => props.setReportSamples(Number(e.target.value))}
                className="mt-1 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1.5 text-xs text-zinc-200"
              >
                <option value={0}>No incluir</option>
                {[1, 2, 3, 4, 5].map((n) => (
                  <option key={n} value={n}>
                    {n} por zona
                  </option>
                ))}
              </select>
            </label>
            <textarea
              value={props.notes}
              onChange={(e) => props.setNotes(e.target.value)}
              placeholder="Notas / overview del lote"
              className="h-28 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
            />
            <p className="text-[11px] text-zinc-500">
              Portada, el mapa del índice de las zonas, sus hectáreas, la dosis con su costo y la curva del
              lote si están cargadas, y la referencia al final. La referencia no define el corte.
            </p>
            <button
              onClick={props.onExport}
              className="w-full rounded-md bg-white py-2 text-sm font-medium text-ink-900"
            >
              Exportar PDF
            </button>
          </div>
        )}
      </div>
    </aside>
  );
}

function loteHectares(zones: Zone[]): number {
  const boundary = zones.find((z) => z.role === "boundary");
  if (boundary) return boundary.area_ha;
  const classes = zones.filter((z) => z.role === "vari_class");
  if (classes.length) return classes.reduce((a, z) => a + z.area_ha, 0);
  return zones.reduce((a, z) => a + z.area_ha, 0);
}

function formatBytes(bytes?: number): string {
  if (!bytes) return "—";
  if (bytes >= 1_073_741_824) return `${(bytes / 1_073_741_824).toFixed(1)} GB`;
  if (bytes >= 1_048_576) return `${(bytes / 1_048_576).toFixed(0)} MB`;
  return `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex justify-between gap-4">
      <span>{label}</span>
      <span className="text-right text-zinc-200">{value}</span>
    </div>
  );
}

function formatClock(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

function weatherSummary(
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
