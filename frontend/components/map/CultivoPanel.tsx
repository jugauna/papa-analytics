"use client";

import { useState } from "react";

import type { Cultivo, SamplePoint } from "@/lib/types";

import { LotCurve } from "./LotCurve";

const pct = (v: number) => `${v.toFixed(0)} %`;
const idx = (v: number) => v.toFixed(2);
const money = (v: number) => `$ ${Math.round(v).toLocaleString("es-AR")}`;

export function CultivoPanel({
  projectId,
  cultivo,
  canEdit,
  busy,
  curtain,
  setCurtain,
  onBuffer,
  onField,
  onCanopy,
  onSeries,
  onCompare,
  onDose,
  onDoseProduct,
  onExport,
  onExclude,
  samples,
  onSuggestSamples,
  onDownloadSamples,
  onClearSamples,
}: {
  cultivo: Cultivo | null;
  projectId: string;
  canEdit: boolean;
  busy: boolean;
  curtain: number;
  setCurtain: (value: number) => void;
  onBuffer: (meters: number) => void;
  onField: (name: string) => void;
  onCanopy: () => void;
  onSeries: () => void;
  onCompare: (otherId: string, kind: "ndvi" | "ndre") => void;
  onDose: (zoneId: string, dose: number) => void;
  onDoseProduct: (data: { dose_product: string; dose_unit: "kg" | "L"; dose_price: number | null }) => void;
  onExport: () => void;
  onExclude: () => void;
  samples: SamplePoint[];
  onSuggestSamples: (perZone: number) => void;
  onDownloadSamples: (perZone: number, format: "kml" | "gpx") => void;
  onClearSamples: () => void;
}) {
  const [perZone, setPerZone] = useState(3);
  const sampled = new Set(samples.map((point) => point.zone_id));
  const unsampled = (cultivo?.doses || []).filter((line) => !sampled.has(line.zone_id));
  const dry = cultivo?.desiccation;
  const flights = cultivo?.flights || [];
  const measured = flights.filter(
    (f) => f.canopy_pct != null || f.ndvi_mean != null || f.vari_mean != null,
  ).length;
  return (
    <div className="space-y-4">
      <div>
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Lote en el tiempo</div>
        <p className="mt-1 text-[11px] text-zinc-500">
          El mismo nombre agrupa vuelos de distintas fechas. La canopia, la diferencia y la desecación usan ese lote.
        </p>
        {canEdit && (
          <form
            className="mt-2 flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              onField(String(data.get("lote") || ""));
            }}
          >
            <input
              name="lote"
              defaultValue={cultivo?.field_name || ""}
              key={cultivo?.field_name || "lote"}
              placeholder="Nombre del lote"
              className="min-w-0 flex-1 rounded-md border border-ink-600 bg-ink-900 px-2 py-1.5 text-xs"
            />
            <button className="rounded-md border border-ink-500 px-2 text-[11px]">Guardar</button>
          </form>
        )}
        <ul className="mt-2 space-y-1 text-[11px] text-zinc-400">
          {flights.map((flight) => (
            <li key={flight.id} className={flight.id === projectId ? "text-zinc-200" : undefined}>
              {flight.name}
              {flight.flight_started_at
                ? ` · ${new Date(flight.flight_started_at).toLocaleDateString("es-AR")}`
                : " · sin fecha"}
              {flight.canopy_pct != null ? ` · canopia ${pct(flight.canopy_pct)}` : ""}
              {flight.ndvi_mean != null ? ` · NDVI ${idx(flight.ndvi_mean)}` : ""}
              {flight.vari_mean != null ? ` · VARI ${idx(flight.vari_mean)}` : ""}
              {!flight.has_lot && (flight.ndvi_mean != null || flight.vari_mean != null)
                ? " · sin lote, toda la imagen"
                : ""}
            </li>
          ))}
        </ul>
        <LotCurve
          title="Canopia"
          flights={flights}
          currentId={projectId}
          value={(f) => f.canopy_pct}
          format={pct}
          domain={[0, 100]}
        />
        <LotCurve
          title="NDVI medio del lote"
          flights={flights}
          currentId={projectId}
          value={(f) => f.ndvi_mean}
          format={idx}
        />
        <LotCurve
          title="VARI medio del lote"
          flights={flights}
          currentId={projectId}
          value={(f) => f.vari_mean}
          format={idx}
        />
        {flights.length > 0 && measured < 2 && (
          <p className="mt-2 text-[11px] text-zinc-500">
            La curva aparece con dos vuelos fechados y medidos.
          </p>
        )}
        {canEdit && cultivo?.series_stale && (
          <button
            onClick={onSeries}
            disabled={busy}
            className="mt-2 w-full rounded-md border border-ink-500 py-1.5 text-xs disabled:opacity-50"
          >
            Actualizar curva
          </button>
        )}
      </div>

      <div>
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Cabeceras</div>
        <p className="mt-1 text-[11px] text-zinc-500">
          El margen entra hacia adentro del lote. Las exclusiones (caminos, monte) también salen del histograma y de las zonas. Volvé a generar las zonas después de cambiarlos.
        </p>
        {canEdit && (
          <form
            className="mt-2 flex items-center gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              const data = new FormData(e.currentTarget);
              onBuffer(Number(data.get("buffer") || 0));
            }}
          >
            <input
              name="buffer"
              type="number"
              min={0}
              max={80}
              step={1}
              defaultValue={cultivo?.buffer_m ?? 0}
              key={String(cultivo?.buffer_m ?? 0)}
              className="w-20 rounded-md border border-ink-600 bg-ink-900 px-2 py-1.5 text-xs"
            />
            <span className="text-[11px] text-zinc-500">metros</span>
            <button className="rounded-md border border-ink-500 px-2 py-1 text-[11px]">Aplicar</button>
          </form>
        )}
        {canEdit && (
          <button
            onClick={onExclude}
            className="mt-2 w-full rounded-md border border-ink-500 py-1.5 text-xs"
          >
            Dibujar exclusión
          </button>
        )}
      </div>

      <div>
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Canopia</div>
        <p className="mt-1 text-[11px] text-zinc-400">
          {cultivo?.canopy_pct != null
            ? `${cultivo.canopy_pct.toFixed(1)} % con ${cultivo.canopy_kind.toUpperCase()}`
            : "Todavía no está medida en este vuelo."}
        </p>
        {cultivo?.canopy_stale && (
          <p className="mt-1 text-[11px] text-amber-300/90">
            Desactualizada: cambió el lote, el margen, una exclusión o el índice. Volvé a medir.
          </p>
        )}
        {canEdit && (
          <button
            onClick={onCanopy}
            disabled={busy}
            className="mt-2 w-full rounded-md bg-sky-600 py-1.5 text-xs font-medium text-white disabled:opacity-50"
          >
            Medir cierre de surco
          </button>
        )}
      </div>

      <div>
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Diferencia y desecación</div>
        <p className="mt-1 text-[11px] text-zinc-500">
          Verde: ganó vigor. Rojo: perdió. La desecación usa NDRE. Sigue verde es el follaje que todavía está en 0,2 o más.
        </p>
        <label className="mt-2 block text-[11px] text-zinc-500">
          Cortina de la diferencia
          <input
            type="range"
            min={0.15}
            max={1}
            step={0.05}
            value={curtain}
            onChange={(e) => setCurtain(Number(e.target.value))}
            className="mt-1 w-full"
          />
        </label>
        {(cultivo?.flights || [])
          .filter((flight) => flight.id !== projectId)
          .map((flight) => (
            <div key={flight.id} className="mt-2 flex gap-1">
              <button
                disabled={busy || !canEdit}
                onClick={() => onCompare(flight.id, "ndvi")}
                className="flex-1 rounded-md border border-ink-600 py-1 text-[11px] disabled:opacity-50"
              >
                NDVI {flight.name}
              </button>
              <button
                disabled={busy || !canEdit}
                onClick={() => onCompare(flight.id, "ndre")}
                className="flex-1 rounded-md border border-ink-600 py-1 text-[11px] disabled:opacity-50"
              >
                NDRE
              </button>
            </div>
          ))}
        {dry && (
          <div className="mt-2 text-[11px] text-zinc-300">
            <div>Contra {dry.other_name || "el otro vuelo"} ({(dry.kind || "").toUpperCase()})</div>
            {dry.mean_diff != null && <div>Diferencia media {dry.mean_diff.toFixed(3)}</div>}
            {dry.gain_pct != null && (
              <div>
                Ganó vigor {dry.gain_pct.toFixed(0)} % · perdió {dry.loss_pct?.toFixed(0)} %
              </div>
            )}
            {dry.ndre_drop != null && (
              <div>
                Caída de NDRE {dry.ndre_drop.toFixed(3)}. Sigue verde {dry.still_green_pct?.toFixed(0)} % (
                {dry.still_green_ha?.toFixed(2)} ha).
              </div>
            )}
          </div>
        )}
      </div>

      <div>
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Muestreo</div>
        <p className="mt-1 text-[11px] text-zinc-500">
          Puntos por zona, dentro del lote y fuera de la cabecera, separados entre sí. El KML abre en Google Earth y el GPX en
          cualquier GPS o app de campo.
        </p>
        {!cultivo?.has_lot || !(cultivo?.doses || []).length ? (
          <p className="mt-2 text-[11px] text-amber-300/90">
            {!cultivo?.has_lot
              ? "Marcá o detectá el lote primero: sin lote no hay cabecera que respetar."
              : "Generá las zonas primero."}
          </p>
        ) : (
          <>
            <label className="mt-2 flex items-center gap-2 text-[11px] text-zinc-400">
              <input
                type="number"
                min={1}
                max={10}
                step={1}
                value={perZone}
                onChange={(e) => setPerZone(Math.min(10, Math.max(1, Number(e.target.value) || 1)))}
                className="w-14 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
              />
              puntos por zona
            </label>
            <div className="mt-2 flex gap-1">
              <button
                onClick={() => onSuggestSamples(perZone)}
                disabled={busy}
                className="flex-1 rounded-md bg-sky-600 py-1.5 text-xs font-medium text-white disabled:opacity-50"
              >
                Ver en el mapa
              </button>
              <button
                onClick={() => onDownloadSamples(perZone, "kml")}
                className="rounded-md border border-ink-500 px-2 text-xs"
              >
                KML
              </button>
              <button
                onClick={() => onDownloadSamples(perZone, "gpx")}
                className="rounded-md border border-ink-500 px-2 text-xs"
              >
                GPX
              </button>
            </div>
            {samples.length > 0 && (
              <div className="mt-2">
                <ul className="space-y-0.5 text-[11px] text-zinc-400">
                  {samples.map((point) => (
                    <li key={point.name} className="flex items-center gap-1.5">
                      <span
                        className="inline-block h-2 w-2 rounded-full ring-1 ring-white"
                        style={{ backgroundColor: point.color }}
                      />
                      <span className="text-zinc-300">{point.name}</span>
                      <span className="tabular-nums text-zinc-500">
                        {point.lat.toFixed(6)}, {point.lon.toFixed(6)}
                      </span>
                    </li>
                  ))}
                </ul>
                {unsampled.length > 0 && (
                  <p className="mt-1 text-[11px] text-amber-300/90">
                    Sin lugar fuera de la cabecera: {unsampled.map((line) => line.name).join(", ")}.
                  </p>
                )}
                <button onClick={onClearSamples} className="mt-1 text-[11px] text-zinc-500 underline">
                  Ocultar puntos
                </button>
              </div>
            )}
          </>
        )}
      </div>

      <div>
        <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Dosis</div>
        <p className="mt-1 text-[11px] text-zinc-500">
          Kilos o litros por hectárea en cada zona. El total es la suma. Con precio se ve el costo, y el Shapefile lleva
          las columnas de dosis y costo.
        </p>
        <form
          className="mt-2 grid grid-cols-[1fr_auto] gap-1"
          key={`${cultivo?.dose_product}-${cultivo?.dose_unit}-${cultivo?.dose_price}`}
          onSubmit={(e) => {
            e.preventDefault();
            const data = new FormData(e.currentTarget);
            const price = String(data.get("precio") || "").replace(",", ".");
            onDoseProduct({
              dose_product: String(data.get("producto") || ""),
              dose_unit: data.get("unidad") === "L" ? "L" : "kg",
              dose_price: price === "" ? null : Math.max(0, Number(price) || 0),
            });
          }}
        >
          <input
            name="producto"
            defaultValue={cultivo?.dose_product || ""}
            disabled={!canEdit}
            placeholder="Producto"
            maxLength={80}
            className="min-w-0 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
          />
          <select
            name="unidad"
            defaultValue={cultivo?.dose_unit || "kg"}
            disabled={!canEdit}
            className="rounded-md border border-ink-600 bg-ink-900 px-1 py-1 text-xs"
          >
            <option value="kg">kg</option>
            <option value="L">L</option>
          </select>
          <input
            name="precio"
            type="number"
            min={0}
            step="any"
            defaultValue={cultivo?.dose_price ?? ""}
            disabled={!canEdit}
            placeholder={`Precio por ${cultivo?.dose_unit || "kg"} ($)`}
            className="min-w-0 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
          />
          {canEdit && <button className="rounded-md border border-ink-500 px-2 text-[11px]">Guardar</button>}
        </form>
        <div className="mt-2 space-y-2">
          {(cultivo?.doses || []).map((line) => (
            <label key={line.zone_id} className="flex items-center justify-between gap-2 text-[11px]">
              <span className="text-zinc-300">
                {line.name}
                <span className="text-zinc-500"> · {line.area_ha.toFixed(2)} ha</span>
                {line.cost != null && line.dose ? (
                  <span className="text-zinc-500"> · {money(line.cost)}</span>
                ) : null}
              </span>
              <input
                type="number"
                min={0}
                step={1}
                defaultValue={line.dose ?? ""}
                key={`${line.zone_id}-${line.dose ?? ""}`}
                disabled={!canEdit}
                onBlur={(e) => onDose(line.zone_id, Number(e.target.value || 0))}
                className="w-20 rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-right"
              />
            </label>
          ))}
        </div>
        <div className="mt-2 text-[11px] text-zinc-200">
          Total {cultivo?.dose_total?.toFixed(1) ?? "0"} {cultivo?.dose_unit || "kg"}
          {cultivo?.dose_cost != null && ` · ${money(cultivo.dose_cost)}`}
          {cultivo?.dose_cost_ha != null && ` · ${money(cultivo.dose_cost_ha)}/ha`}
        </div>
        {canEdit && (
          <button
            onClick={onExport}
            disabled={busy}
            className="mt-2 w-full rounded-md border border-ink-500 py-1.5 text-xs disabled:opacity-50"
          >
            Exportar Shapefile
          </button>
        )}
      </div>
    </div>
  );
}
