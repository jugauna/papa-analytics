"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/lib/api";
import { saveBlob } from "@/lib/download";
import { readPref, writePref } from "@/lib/prefs";
import { geodesicAreaM2, ringRadiusM } from "@/lib/geo";
import type { AuthUser, DrawTool, Histogram, Layer, Project } from "@/lib/types";
import { AppHeader } from "./AppHeader";
import { CultivoPanel } from "./map/CultivoPanel";
import { Inspector, type Tab } from "./map/Inspector";
import type { IndexKind } from "./map/inspector/shared";
import { LayerPanel, type Overlay } from "./map/LayerPanel";
import { DrawToolbar, EmptyMap, StatusBars } from "./workspace/parts";
import { useCultivo } from "./workspace/useCultivo";
import { useOdmFlight } from "./workspace/useOdmFlight";
import { useStatus } from "./workspace/useStatus";
import { useZones } from "./workspace/useZones";

const MapCanvas = dynamic(() => import("./map/MapCanvas").then((m) => m.MapCanvas), {
  ssr: false,
});

const INDEX_KINDS: IndexKind[] = ["vari", "tgi", "ndvi", "ndre"];
const INDEX_LABELS: Record<IndexKind, string> = { vari: "VARI", tgi: "TGI", ndvi: "NDVI", ndre: "NDRE" };

export function ProjectWorkspace({ projectId }: { projectId: string }) {
  const { busy, setBusy, error, setError, run } = useStatus();
  const [project, setProject] = useState<Project | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [tab, setTab] = useState<Tab>("visual");
  const [tool, setTool] = useState<DrawTool>("pan");
  const [sheet, setSheet] = useState<null | "layers" | "inspect">(null);
  const [indexStartedAt, setIndexStartedAt] = useState<number | null>(null);
  const [clock, setClock] = useState(() => Date.now());
  const mapRef = useRef<{ capture: () => string | null } | null>(null);
  const canEdit = user?.role === "admin" || user?.role === "editor";

  // Capas prendidas y el índice activo.
  const [opacity, setOpacity] = useState(1);
  const [visible, setVisible] = useState<Record<string, boolean>>({
    orthomosaic: true,
    multispectral: false,
    dsm: false,
    vari: false,
    tgi: false,
    ndvi: false,
    ndre: false,
    difference: false,
  });
  const [zoneKind, setZoneKind] = useState<IndexKind | null>(null);
  // Vectores apagados. El lote, las zonas y los puntos se ven salvo que se apaguen acá.
  // Se recuerdan en este navegador, como "Zonas y lote" y "Mapa base satelital" en Papa Field.
  const [hiddenOverlays, setHiddenOverlays] = useState<Set<string>>(() => new Set());
  const [satellite, setSatellite] = useState(true);
  useEffect(() => {
    setHiddenOverlays(new Set(readPref<string[]>("capas-ocultas", [])));
    setSatellite(readPref("satelital", true));
  }, []);
  const visibleRef = useRef(visible);
  visibleRef.current = visible;
  const [histogram, setHistogram] = useState<Histogram | null>(null);
  const [variRange, setVariRange] = useState<[number, number]>([-0.4, 0.4]);
  const [colormap, setColormap] = useState("rdylgn");
  const [solid, setSolid] = useState(false);
  const [equalize, setEqualize] = useState(false);

  // Generar índices.
  const [showIndex, setShowIndex] = useState(false);
  const [wantVari, setWantVari] = useState(true);
  const [wantTgi, setWantTgi] = useState(false);
  const [wantNdvi, setWantNdvi] = useState(false);
  const [wantNdre, setWantNdre] = useState(false);

  // Informe.
  const [notes, setNotes] = useState("");
  const [weatherSky, setWeatherSky] = useState("");
  const [reportSamples, setReportSamples] = useState(0);

  const layers = useMemo(() => project?.layers ?? [], [project?.layers]);
  const layerByKind = useMemo(() => {
    const map: Partial<Record<string, Layer>> = {};
    for (const layer of layers) map[layer.kind] = layer;
    return map;
  }, [layers]);
  const activeKind: IndexKind | null =
    zoneKind && visible[zoneKind] && layerByKind[zoneKind]
      ? zoneKind
      : INDEX_KINDS.find((kind) => visible[kind] && layerByKind[kind]) ?? null;
  const activeLayer = activeKind ? layerByKind[activeKind] : undefined;

  function trackVisible(
    updater: Record<string, boolean> | ((prev: Record<string, boolean>) => Record<string, boolean>),
  ) {
    const prev = visibleRef.current;
    const next = typeof updater === "function" ? updater(prev) : updater;
    const turned = INDEX_KINDS.filter((kind) => next[kind] && !prev[kind]);
    if (turned.length) setZoneKind(turned[turned.length - 1]);
    visibleRef.current = next;
    setVisible(next);
  }

  const showIndexLayer = (kind: IndexKind) => {
    setZoneKind(kind);
    setVisible((v) => ({ ...v, [kind]: true }));
  };

  const zonesState = useZones({
    projectId,
    projectName: project?.name || "",
    activeKind,
    hasVari: Boolean(layerByKind.vari),
    run,
    ui: { setTab, setTool, closeSheet: () => setSheet(null), showIndex: showIndexLayer, setError },
  });
  const { zones } = zonesState;

  const load = useCallback(async () => {
    const [proj, z, crop] = await Promise.all([
      api.getProject(projectId),
      api.listZones(projectId),
      api.cultivo(projectId).catch(() => null),
    ]);
    setProject(proj);
    zonesState.setZones(z);
    crops.setCultivo(crop);
    setNotes(proj.notes || "");
    setWeatherSky(proj.weather_sky || "");
    if (proj.has_vari) setVisible((v) => ({ ...v, vari: true }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  const crops = useCultivo({
    projectId,
    projectName: project?.name || "",
    run,
    onZone: (zone) => zonesState.replaceZone(zone),
    onCompared: async () => {
      await load();
      setVisible((v) => ({ ...v, difference: true }));
      setTab("cultivo");
    },
  });

  const flight = useOdmFlight({
    projectId,
    setBusy,
    setError,
    onCompleted: async (job) => {
      await load();
      setVisible((v) => (job.sensor === "ms" ? { ...v, multispectral: true } : { ...v, orthomosaic: true }));
    },
  });

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => {
        window.location.href = "/login";
      });
    load().catch((err) => setError(err.message));
  }, [load, setError]);

  useEffect(() => {
    if (!flight.running && indexStartedAt == null) return;
    const id = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [flight.running, indexStartedAt]);

  useEffect(() => {
    if (zonesState.draft.geom) {
      setTab("anotaciones");
      setSheet("inspect");
    }
  }, [zonesState.draft.geom]);

  useEffect(() => {
    if (flight.showFlight || showIndex) setSheet("layers");
  }, [flight.showFlight, showIndex]);

  useEffect(() => {
    if (!activeLayer) return;
    setVariRange([activeLayer.value_min, activeLayer.value_max]);
    // Solo al cambiar de capa o de rango guardado, no en cada render del objeto.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeKind, activeLayer?.id, activeLayer?.value_min, activeLayer?.value_max]);

  const boundaryId = zones.find((z) => z.role === "boundary")?.id;
  const exclusionKey = zones
    .filter((z) => z.role === "exclusion")
    .map((z) => z.id)
    .join(",");

  useEffect(() => {
    if (!activeKind) return;
    const timer = window.setTimeout(() => {
      api
        .histogram(projectId, activeKind, variRange[0], variRange[1])
        .then(setHistogram)
        .catch(() => undefined);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [projectId, activeKind, boundaryId, exclusionKey, crops.cultivo?.buffer_m, variRange]);

  async function rename(name: string) {
    const updated = await api.updateProject(projectId, { name });
    setProject((p) => (p ? { ...p, name: updated.name } : p));
  }

  const setFlightDate = (iso: string | null) =>
    run("", async () => {
      await api.updateProject(projectId, { flight_started_at: iso });
      await load();
    }, "No se pudo guardar la fecha del vuelo");

  const upload = (file: File, kind: "orthomosaic" | "dsm") =>
    run(kind === "orthomosaic" ? "Importando ortomosaico…" : "Importando DSM…", async () => {
      await api.uploadRaster(projectId, file, kind);
      await load();
    }, "Error al importar");

  const sample = () =>
    run("Generando mosaico de prueba…", async () => {
      await api.createSample(projectId);
      await load();
    }, "Error");

  async function generateIndex() {
    const indices = INDEX_KINDS.filter(
      (kind) => ({ vari: wantVari, tgi: wantTgi, ndvi: wantNdvi, ndre: wantNdre })[kind],
    );
    if (!indices.length) return;
    setIndexStartedAt(Date.now());
    setClock(Date.now());
    setError("");
    try {
      for (let i = 0; i < indices.length; i++) {
        const kind = indices[i];
        setBusy(`${INDEX_LABELS[kind]}, ${i + 1} de ${indices.length}`);
        await api.generateIndices(projectId, [kind]);
      }
      await load();
      const last = indices[indices.length - 1];
      setZoneKind(last);
      setVisible((v) => ({ ...v, vari: false, tgi: false, ndvi: false, ndre: false, [last]: true }));
      setShowIndex(false);
      setTab("visual");
    } catch (err) {
      await load().catch(() => undefined);
      setError(err instanceof Error ? err.message : "Error al generar índice");
    } finally {
      setBusy("");
      setIndexStartedAt(null);
    }
  }

  const exportPdf = () =>
    run("Generando PDF…", async () => {
      // El visor baja el informe con sus notas, pero no las guarda en el proyecto.
      if (canEdit) await api.updateProject(projectId, { notes });
      const blob = await api.reportPdf(projectId, {
        notes,
        include_rgb: true,
        include_vari: Boolean(
          activeKind ? layerByKind[activeKind] : layerByKind.ndvi || layerByKind.ndre || layerByKind.vari || layerByKind.tgi,
        ),
        include_dsm: Boolean(layerByKind.dsm),
        rgb_image: mapRef.current?.capture() ?? null,
        vari_min: activeKind ? variRange[0] : undefined,
        vari_max: activeKind ? variRange[1] : undefined,
        index_kind: activeKind || "",
        colormap,
        weather_sky: weatherSky,
        samples_per_zone: reportSamples,
      });
      saveBlob(blob, `${project?.name || "informe"}.pdf`);
    }, "Error PDF");

  const overlays: Overlay[] = [
    { key: "boundary", label: "Lote", color: "#ffffff" },
    { key: "vari_class", label: "Zonas", color: "linear-gradient(90deg,#e4c44a,#7cb342,#1b7a3d)" },
    { key: "exclusion", label: "Exclusiones", color: "#f97316" },
    { key: "still_green", label: "Sigue verde", color: "#22c55e" },
    { key: "annotation", label: "Anotaciones", color: "#f472b6" },
  ].map((item) => ({
    ...item,
    count: zones.filter((z) => (z.role || "annotation") === item.key).length,
    visible: !hiddenOverlays.has(item.key),
  }));
  overlays.push({
    key: "samples",
    label: "Puntos de muestreo",
    color: "#ffffff",
    count: crops.samples.length,
    visible: !hiddenOverlays.has("samples"),
  });
  const toggleOverlay = (key: string) =>
    setHiddenOverlays((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      writePref("capas-ocultas", Array.from(next));
      return next;
    });
  const toggleSatellite = () =>
    setSatellite((on) => {
      writePref("satelital", !on);
      return !on;
    });
  // La zona elegida se sigue viendo aunque su grupo esté apagado, para poder editarla.
  const mapZones = zones.filter(
    (z) => !hiddenOverlays.has(z.role || "annotation") || z.id === zonesState.selectedZoneId,
  );

  const draftRing = zonesState.draft.geom?.coordinates[0] as [number, number][] | undefined;
  const draftArea = draftRing ? geodesicAreaM2(draftRing) : 0;
  const draftRadius = draftRing ? ringRadiusM(draftRing) : 0;

  if (!project) {
    return (
      <div className="flex h-dvh items-center justify-center bg-ink-900 text-sm text-zinc-400">
        {error || "Cargando proyecto…"}
      </div>
    );
  }

  return (
    <div className="flex h-dvh flex-col bg-ink-900">
      {user ? (
        <AppHeader
          user={user}
          current="visor"
          left={
            <div className="flex min-w-0 items-center gap-2">
              <Link href="/" className="shrink-0 text-zinc-400 hover:text-white" title="Proyectos">
                ☰
              </Link>
              {canEdit ? (
                <input
                  defaultValue={project.name}
                  onBlur={(e) => rename(e.target.value)}
                  className="min-w-0 max-w-[28vw] truncate bg-transparent text-sm font-medium outline-none lg:max-w-[12rem]"
                />
              ) : (
                <div className="min-w-0 max-w-[28vw] truncate text-sm font-medium">{project.name}</div>
              )}
              <button
                onClick={() => {
                  setTab("reporte");
                  setSheet("inspect");
                }}
                className="hidden rounded-md border border-ink-600 px-2 py-1 text-[11px] text-zinc-200 hover:border-zinc-400 sm:inline"
              >
                Exportar
              </button>
            </div>
          }
        />
      ) : (
        <header className="flex h-12 shrink-0 items-center border-b border-ink-700 px-3 text-sm text-zinc-400">
          Cargando…
        </header>
      )}

      <StatusBars
        busy={busy}
        error={error}
        clearError={() => setError("")}
        job={flight.job}
        startedAt={indexStartedAt}
        clock={clock}
      />

      <div className="relative flex min-h-0 flex-1">
        {sheet && (
          <button
            type="button"
            aria-label="Cerrar panel"
            className="absolute inset-0 z-30 bg-black/50 lg:hidden"
            onClick={() => setSheet(null)}
          />
        )}
        <div
          className={`h-full min-h-0 w-[260px] shrink-0 ${
            sheet === "layers" ? "max-lg:flex" : "max-lg:hidden"
          } max-lg:absolute max-lg:inset-y-0 max-lg:left-0 max-lg:z-40 max-lg:w-[min(20rem,90vw)] max-lg:flex-col lg:relative lg:flex lg:flex-col`}
        >
          <LayerPanel
            layers={layers}
            visible={visible}
            setVisible={trackVisible}
            showIndex={showIndex}
            setShowIndex={setShowIndex}
            wantVari={wantVari}
            setWantVari={setWantVari}
            wantTgi={wantTgi}
            setWantTgi={setWantTgi}
            wantNdvi={wantNdvi}
            setWantNdvi={setWantNdvi}
            wantNdre={wantNdre}
            setWantNdre={setWantNdre}
            onGenerate={generateIndex}
            busy={Boolean(busy)}
            onUpload={upload}
            onSample={sample}
            showFlight={flight.showFlight}
            setShowFlight={flight.setShowFlight}
            odm={flight.odm}
            incoming={flight.incoming}
            preset={flight.preset}
            setPreset={flight.setPreset}
            sensor={flight.sensor}
            setSensor={flight.setSensor}
            selectedIncoming={flight.selectedIncoming}
            setSelectedIncoming={flight.setSelectedIncoming}
            fileLabel={flight.fileLabel}
            onPickFiles={flight.pickFiles}
            onStartFlight={flight.start}
            job={flight.job}
            onCancelJob={flight.cancel}
            canEdit={canEdit}
            overlays={overlays}
            onToggleOverlay={toggleOverlay}
            satellite={satellite}
            onToggleSatellite={toggleSatellite}
          />
        </div>

        <div className="relative min-h-0 min-w-0 flex-1">
          <DrawToolbar
            tool={tool}
            canEdit={canEdit}
            setTool={(next) => {
              setTool(next);
              if (next === "circle" && zonesState.draft.name === "ÁREA") zonesState.draft.setName("CÍRCULO");
            }}
          />
          {tool === "circle" && zonesState.draft.geom && (
            <div className="pointer-events-none absolute left-3 top-12 z-10 rounded-md border border-ink-600 bg-ink-800/95 px-2 py-1 text-[11px] text-zinc-200">
              Radio {draftRadius.toFixed(1)} m
            </div>
          )}
          <MapCanvas
            ref={mapRef}
            layers={layers}
            zones={mapZones}
            visible={visible}
            opacity={opacity}
            tool={tool}
            selectedZoneId={zonesState.selectedZoneId}
            onSelectZone={zonesState.setSelectedZoneId}
            draftGeom={zonesState.draft.geom}
            onDraft={zonesState.draft.setGeom}
            onCancelDraft={zonesState.draft.cancel}
            onUpdateZone={zonesState.updateZoneGeom}
            variRange={variRange}
            indexKind={activeKind}
            colormap={colormap}
            solid={solid}
            equalize={equalize}
            histogram={histogram}
            curtain={crops.curtain}
            samples={hiddenOverlays.has("samples") ? [] : crops.samples}
            satellite={satellite}
          />
          {!layerByKind.orthomosaic && (
            <EmptyMap
              canEdit={canEdit}
              onFlight={() => flight.setShowFlight(true)}
              onUpload={(file) => upload(file, "orthomosaic")}
              onSample={sample}
            />
          )}
        </div>

        <div
          className={`h-full min-h-0 w-[320px] shrink-0 ${
            sheet === "inspect" ? "max-lg:flex" : "max-lg:hidden"
          } max-md:absolute max-md:inset-x-0 max-md:bottom-0 max-md:top-auto max-md:z-40 max-md:h-[min(72vh,32rem)] max-md:w-full max-md:flex-col max-md:rounded-t-xl md:max-lg:absolute md:max-lg:inset-y-0 md:max-lg:right-0 md:max-lg:left-auto md:max-lg:z-40 md:max-lg:w-[min(22rem,90vw)] md:max-lg:flex-col lg:relative lg:flex lg:flex-col`}
        >
          <div className="flex items-center justify-between border-b border-ink-700 px-3 py-2 lg:hidden">
            <span className="text-xs font-medium uppercase tracking-wide text-zinc-300">Análisis</span>
            <button type="button" className="text-zinc-400" onClick={() => setSheet(null)}>
              Cerrar
            </button>
          </div>
          <Inspector
            tab={tab}
            setTab={setTab}
            project={project}
            layers={layers}
            zones={zones}
            busy={Boolean(busy)}
            canEdit={canEdit}
            onFlightDate={setFlightDate}
            view={{
              opacity,
              setOpacity,
              histogram,
              variRange,
              setVariRange,
              colormap,
              setColormap,
              solid,
              setSolid,
              equalize,
              setEqualize,
              zoneKind: activeKind,
            }}
            zoneControls={{
              selectedZoneId: zonesState.selectedZoneId,
              setSelectedZoneId: zonesState.setSelectedZoneId,
              stats: zonesState.stats,
              onDelete: zonesState.removeZone,
              onAutoZones: zonesState.generateIndexZones,
              onDetectLote: zonesState.detectLote,
              onReading: zonesState.generateReading,
              onImportLote: zonesState.importLote,
              onExportZones: zonesState.exportZones,
              onPromoteBoundary: zonesState.promoteBoundary,
            }}
            draft={{
              geom: zonesState.draft.geom,
              name: zonesState.draft.name,
              setName: zonesState.draft.setName,
              color: zonesState.draft.color,
              setColor: zonesState.draft.setColor,
              desc: zonesState.draft.desc,
              setDesc: zonesState.draft.setDesc,
              area: draftArea,
              radius: tool === "circle" ? draftRadius : 0,
              onSave: zonesState.saveDraft,
              onSaveLote: zonesState.saveLote,
              onCancel: zonesState.draft.cancel,
            }}
            report={{
              notes,
              setNotes,
              weatherSky,
              setWeatherSky,
              samples: reportSamples,
              setSamples: setReportSamples,
              onExport: exportPdf,
            }}
            cultivoPanel={
              <CultivoPanel
                projectId={projectId}
                cultivo={crops.cultivo}
                canEdit={canEdit}
                busy={Boolean(busy)}
                curtain={crops.curtain}
                setCurtain={crops.setCurtain}
                onBuffer={crops.saveBuffer}
                onField={crops.saveField}
                onCanopy={crops.measureCanopy}
                onSeries={crops.refreshSeries}
                onCompare={crops.compare}
                onDose={crops.saveDose}
                onDoseProduct={crops.saveDoseProduct}
                onExport={crops.exportVra}
                samples={crops.samples}
                onSuggestSamples={crops.suggestSamples}
                onDownloadSamples={crops.downloadSamples}
                onClearSamples={crops.clearSamples}
                onExclude={zonesState.startExclusion}
              />
            }
          />
        </div>
      </div>
      <div className="relative z-50 grid shrink-0 grid-cols-2 border-t border-ink-700 bg-ink-850 pb-[env(safe-area-inset-bottom)] lg:hidden">
        <button
          type="button"
          onClick={() => setSheet((s) => (s === "layers" ? null : "layers"))}
          className={`py-3 text-sm ${sheet === "layers" ? "text-white" : "text-zinc-400"}`}
        >
          Capas
        </button>
        <button
          type="button"
          onClick={() => setSheet((s) => (s === "inspect" ? null : "inspect"))}
          className={`py-3 text-sm ${sheet === "inspect" ? "text-white" : "text-zinc-400"}`}
        >
          Análisis
        </button>
      </div>
    </div>
  );
}
