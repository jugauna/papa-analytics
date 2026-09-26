"use client";

export type HudEdge = { x: number; y: number; label: string };

export type HudModel = {
  show: boolean;
  area: { x: number; y: number; text: string } | null;
  edges: HudEdge[];
  canConfirm: boolean;
  ruler: boolean;
};

export function DrawHud({
  hud,
  onCancel,
  onConfirm,
  onToggleRuler,
}: {
  hud: HudModel;
  onCancel: () => void;
  onConfirm: () => void;
  onToggleRuler: () => void;
}) {
  if (!hud.show) return null;
  return (
    <div className="pointer-events-none absolute inset-0 z-20">
      {hud.ruler &&
        hud.edges.map((edge, i) => (
          <div
            key={`${edge.label}-${i}`}
            className="absolute -translate-x-1/2 -translate-y-1/2 rounded bg-ink-900/90 px-1.5 py-0.5 text-[11px] tabular-nums text-white shadow"
            style={{ left: edge.x, top: edge.y }}
          >
            {edge.label}
          </div>
        ))}
      {hud.area && (
        <div
          className="absolute -translate-x-1/2 -translate-y-full rounded-md bg-ink-900/95 px-2 py-1 text-[11px] font-medium text-white shadow"
          style={{ left: hud.area.x, top: hud.area.y - 8 }}
        >
          {hud.area.text}
        </div>
      )}
      <div
        className="pointer-events-auto absolute left-3 top-14 z-30 flex items-center gap-1 rounded-full border border-zinc-200 bg-white p-1 shadow-lg"
        onMouseDown={(e) => e.stopPropagation()}
        onPointerDown={(e) => e.stopPropagation()}
        onClick={(e) => e.stopPropagation()}
      >
        <button
          type="button"
          title="Cancelar"
          onClick={onCancel}
          className="flex h-8 w-8 items-center justify-center rounded-full text-zinc-700 hover:bg-zinc-100"
        >
          ✕
        </button>
        <button
          type="button"
          title="Cerrar lote"
          disabled={!hud.canConfirm}
          onClick={onConfirm}
          className={`flex h-8 w-8 items-center justify-center rounded-full ${
            hud.canConfirm ? "text-emerald-700 hover:bg-emerald-50" : "text-zinc-300"
          }`}
        >
          ✓
        </button>
        <button
          type="button"
          title="Mediciones"
          onClick={onToggleRuler}
          className={`flex h-8 w-8 items-center justify-center rounded-full ${
            hud.ruler ? "bg-sky-100 text-sky-800" : "text-zinc-700 hover:bg-zinc-100"
          }`}
        >
          <span className="text-sm">▭</span>
        </button>
      </div>
    </div>
  );
}

export function fmtMeters(m: number): string {
  return `${m.toLocaleString("es-AR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} m`;
}

export function fmtHectares(m2: number): string {
  return `área total ${(m2 / 10000).toLocaleString("es-AR", {
    minimumFractionDigits: 3,
    maximumFractionDigits: 3,
  })} ha`;
}

export function openRing(geom: GeoJSON.Polygon | null): [number, number][] {
  if (!geom?.coordinates?.[0]?.length) return [];
  const ring = geom.coordinates[0] as [number, number][];
  if (ring.length < 2) return ring.map((p) => [p[0], p[1]]);
  const first = ring[0];
  const last = ring[ring.length - 1];
  const closed = first[0] === last[0] && first[1] === last[1];
  return (closed ? ring.slice(0, -1) : ring).map((p) => [p[0], p[1]]);
}
