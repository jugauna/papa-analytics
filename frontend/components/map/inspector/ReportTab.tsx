import type { Project } from "@/lib/types";
import { type ReportControls, weatherSummary } from "./shared";

const SKIES = ["Despejado", "Parcialmente nublado", "Nublado", "Lluvia", "Ventoso"];

export function ReportTab({ project, report, busy }: { project: Project; report: ReportControls; busy: boolean }) {
  return (
    <div className="space-y-3">
      <div className="text-xs font-medium uppercase tracking-wide text-zinc-300">Informe en PDF</div>
      <div className="rounded-md border border-ink-700 p-2 text-[11px] text-zinc-400">
        <div>
          Vuelo{" "}
          <span className="text-zinc-200">
            {project.flight_started_at
              ? new Date(project.flight_started_at).toLocaleString("es-AR")
              : "sin fecha (se carga en Info)"}
          </span>
        </div>
        <div className="mt-1">
          Clima <span className="text-zinc-200">{weatherSummary(project.weather, report.weatherSky || project.weather_sky)}</span>
        </div>
      </div>
      <label className="block text-[11px] uppercase text-zinc-500">
        Cielo (opcional)
        <select
          value={report.weatherSky}
          onChange={(e) => report.setWeatherSky(e.target.value)}
          className="mt-1 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1.5 text-xs text-zinc-200"
        >
          <option value="">Automático (Open-Meteo)</option>
          {SKIES.map((sky) => (
            <option key={sky} value={sky}>
              {sky}
            </option>
          ))}
        </select>
      </label>
      <label className="block text-[11px] uppercase text-zinc-500">
        Puntos de muestreo
        <select
          value={report.samples}
          onChange={(e) => report.setSamples(Number(e.target.value))}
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
        value={report.notes}
        onChange={(e) => report.setNotes(e.target.value)}
        placeholder="Notas / overview del lote"
        className="h-28 w-full rounded-md border border-ink-600 bg-ink-900 px-2 py-1 text-xs"
      />
      <p className="text-[11px] text-zinc-500">
        Portada, el mapa del índice de las zonas, sus hectáreas, la dosis con su costo y la curva del lote si están
        cargadas, y la referencia al final. La referencia no define el corte.
      </p>
      <button
        onClick={report.onExport}
        disabled={busy}
        className="w-full rounded-md bg-white py-2 text-sm font-medium text-ink-900 disabled:opacity-50"
      >
        Exportar PDF
      </button>
    </div>
  );
}
