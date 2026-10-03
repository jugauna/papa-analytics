import type { Layer, Zone } from "@/lib/types";
import { INDEX_LABELS, type DraftControls, type ZoneControls } from "./shared";

const GROUPS = [
  ["boundary", "Lote"],
  ["exclusion", "Exclusiones"],
  ["vari_class", "Zonas"],
  ["still_green", "Sigue verde"],
  ["annotation", "Anotaciones"],
] as const;

export function ZonesTab({
  layers,
  zones,
  controls,
  draft,
  canEdit,
}: {
  layers: Layer[];
  zones: Zone[];
  controls: ZoneControls;
  draft: DraftControls;
  canEdit: boolean;
}) {
  return (
    <div className="space-y-3">
      {canEdit && draft.geom && <DraftCard draft={draft} />}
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
                if (file) controls.onImportLote(file);
                e.target.value = "";
              }}
            />
          </label>
        )}
        <button
          onClick={controls.onExportZones}
          className="flex-1 rounded-md border border-ink-600 py-1.5 text-[11px] text-zinc-300 hover:border-zinc-400"
        >
          Exportar GeoJSON
        </button>
      </div>
      {GROUPS.map(([role, title]) => {
        const items = zones.filter((z) => (z.role || "annotation") === role);
        if (!items.length) return null;
        return (
          <div key={role} className="space-y-2">
            <div className="text-[11px] uppercase tracking-wide text-zinc-500">{title}</div>
            {items.map((zone) => (
              <ZoneCard key={zone.id} zone={zone} controls={controls} canEdit={canEdit} />
            ))}
          </div>
        );
      })}
      {!zones.length && !draft.geom && (
        <p className="text-xs text-zinc-500">
          Dibujá el lote (Área + Guardar lote) o importá GeoJSON/KML. Después generá zonas del índice prendido.
        </p>
      )}
      <IndexReferences layers={layers} />
    </div>
  );
}

function DraftCard({ draft }: { draft: DraftControls }) {
  return (
    <div className="rounded-lg border border-pink-500/40 bg-ink-800 p-3">
      <div className="mb-2 text-xs font-medium">Nueva área</div>
      <input
        value={draft.name}
        onChange={(e) => draft.setName(e.target.value)}
        className="mb-2 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-sm"
      />
      <div className="mb-2 text-xs text-zinc-400">
        {(draft.area / 10000).toFixed(3)} ha · {draft.area.toFixed(0)} m²
        {draft.radius ? ` · radio ${draft.radius.toFixed(1)} m` : ""}
      </div>
      <input
        type="color"
        value={draft.color}
        onChange={(e) => draft.setColor(e.target.value)}
        className="mb-2 h-8 w-full bg-transparent"
      />
      <textarea
        value={draft.desc}
        onChange={(e) => draft.setDesc(e.target.value)}
        placeholder="Descripción"
        className="mb-2 h-16 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
      />
      <div className="flex flex-col gap-2">
        <div className="flex gap-2">
          <button onClick={draft.onSaveLote} className="flex-1 rounded-md bg-white py-1.5 text-xs font-medium text-ink-900">
            Guardar lote
          </button>
          <button onClick={draft.onSave} className="flex-1 rounded-md bg-sky-600 py-1.5 text-xs">
            Anotación
          </button>
        </div>
        <button onClick={draft.onCancel} className="text-xs text-zinc-400">
          Descartar
        </button>
      </div>
    </div>
  );
}

function ZoneCard({ zone, controls, canEdit }: { zone: Zone; controls: ZoneControls; canEdit: boolean }) {
  const s = controls.stats[zone.id];
  return (
    <button
      onClick={() => controls.setSelectedZoneId(zone.id)}
      className={`w-full rounded-lg border p-3 text-left ${
        controls.selectedZoneId === zone.id ? "border-pink-400" : "border-ink-600 hover:border-ink-500"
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
              controls.onDelete(zone.id);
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
      {canEdit && (zone.role || "annotation") === "annotation" && (
        <span
          onClick={(e) => {
            e.stopPropagation();
            controls.onPromoteBoundary(zone.id);
          }}
          className="mt-2 inline-block text-[11px] text-sky-400 hover:text-sky-200"
        >
          Usar como lote
        </span>
      )}
    </button>
  );
}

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
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Referencia VARI, no es una regla</div>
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
          <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Referencia NDVI, no es una regla</div>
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
