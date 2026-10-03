"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, geodesicAreaM2, ringRadiusM } from "@/lib/api";
import type {
  AuthUser,
  DrawTool,
  Histogram,
  IncomingFolder,
  Layer,
  OdmJob,
  OdmStatus,
  Project,
  Sensor,
  Zone,
  ZoneStats,
  Cultivo,
  SamplePoint,
} from "@/lib/types";
import { formatElapsed, jobElapsedSeconds } from "@/lib/time";
import { AppHeader } from "./AppHeader";
import { Inspector } from "./map/Inspector";
import { CultivoPanel } from "./map/CultivoPanel";
import { LayerPanel } from "./map/LayerPanel";

const MapCanvas = dynamic(() => import("./map/MapCanvas").then((m) => m.MapCanvas), {
  ssr: false,
});

type CaptureHandle = {
  capture: () => string | null;
};

type IndexKind = "vari" | "tgi" | "ndvi" | "ndre";
const INDEX_KINDS: IndexKind[] = ["vari", "tgi", "ndvi", "ndre"];
const INDEX_LABELS: Record<IndexKind, string> = {
  vari: "VARI",
  tgi: "TGI",
  ndvi: "NDVI",
  ndre: "NDRE",
};

export function ProjectWorkspace({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<Project | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [indexStartedAt, setIndexStartedAt] = useState<number | null>(null);
  const [cultivo, setCultivo] = useState<Cultivo | null>(null);
  const [curtain, setCurtain] = useState(0.75);
  const [samples, setSamples] = useState<SamplePoint[]>([]);
  const [tab, setTab] = useState<"visual" | "anotaciones" | "info" | "reporte" | "cultivo">("visual");
  const [tool, setTool] = useState<DrawTool>("pan");
  const [selectedZoneId, setSelectedZoneId] = useState<string | null>(null);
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
  const visibleRef = useRef(visible);
  const [draftGeom, setDraftGeom] = useState<GeoJSON.Polygon | null>(null);
  const [draftName, setDraftName] = useState("ÁREA");
  const [draftColor, setDraftColor] = useState("#f472b6");
  const [draftDesc, setDraftDesc] = useState("");
  const [draftRole, setDraftRole] = useState<"annotation" | "exclusion">("annotation");
  const [histogram, setHistogram] = useState<Histogram | null>(null);
  const [variRange, setVariRange] = useState<[number, number]>([-0.4, 0.4]);
  const [colormap, setColormap] = useState("rdylgn");
  const [solid, setSolid] = useState(false);
  const [equalize, setEqualize] = useState(false);
  const [stats, setStats] = useState<Record<string, ZoneStats>>({});
  const [notes, setNotes] = useState("");
  const [weatherSky, setWeatherSky] = useState("");
  const [reportSamples, setReportSamples] = useState(0);
  const [showIndex, setShowIndex] = useState(false);
  const [showFlight, setShowFlight] = useState(false);
  const [wantVari, setWantVari] = useState(true);
  const [wantTgi, setWantTgi] = useState(false);
  const [wantNdvi, setWantNdvi] = useState(false);
  const [wantNdre, setWantNdre] = useState(false);
  const [odm, setOdm] = useState<OdmStatus | null>(null);
  const [incoming, setIncoming] = useState<IncomingFolder[]>([]);
  const [preset, setPreset] = useState("rapido");
  const [sensor, setSensor] = useState<Sensor>("rgb");
  const [selectedIncoming, setSelectedIncoming] = useState("");
  const [flightFiles, setFlightFiles] = useState<File[]>([]);
  const [job, setJob] = useState<OdmJob | null>(null);
  const [clock, setClock] = useState(() => Date.now());
  const [user, setUser] = useState<AuthUser | null>(null);
  const [sheet, setSheet] = useState<null | "layers" | "inspect">(null);
  const mapRef = useRef<CaptureHandle | null>(null);
  const canEdit = user?.role === "admin" || user?.role === "editor";

  const layers = project?.layers ?? [];
  const layerByKind = useMemo(() => {
    const map: Partial<Record<string, Layer>> = {};
    for (const layer of layers) map[layer.kind] = layer;
    return map;
  }, [layers]);
  visibleRef.current = visible;
  const activeKind: IndexKind | null =
    zoneKind && visible[zoneKind] && layerByKind[zoneKind]
      ? zoneKind
      : INDEX_KINDS.find((kind) => visible[kind] && layerByKind[kind]) ?? null;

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

  const load = useCallback(async () => {
    const [proj, z, crop] = await Promise.all([
      api.getProject(projectId),
      api.listZones(projectId),
      api.cultivo(projectId).catch(() => null),
    ]);
    setProject(proj);
    setZones(z);
    setCultivo(crop);
    setNotes(proj.notes || "");
    setWeatherSky(proj.weather_sky || "");
    if (proj.has_vari) {
      setVisible((v) => ({ ...v, vari: true }));
    }
  }, [projectId]);

  useEffect(() => {
    api
      .me()
      .then(setUser)
      .catch(() => {
        window.location.href = "/login";
      });
    load().catch((err) => setError(err.message));
    api
      .listOdmJobs(projectId)
      .then((jobs) => {
        const latest = jobs[0] || null;
        setJob(latest);
        if (latest?.status === "failed") {
          setShowFlight(true);
          setError(
            `Falló a los ${formatElapsed(jobElapsedSeconds(latest))}. ${latest.message || "Error al procesar el vuelo"}`,
          );
        }
      })
      .catch(() => undefined);
  }, [load, projectId]);

  useEffect(() => {
    if (!showFlight) return;
    const loadOdm = () => {
      api.odmStatus().then(setOdm).catch(() => undefined);
      api.odmIncoming().then((res) => setIncoming(res.folders)).catch(() => undefined);
    };
    loadOdm();
    const timer = window.setInterval(loadOdm, 15000);
    return () => window.clearInterval(timer);
  }, [showFlight]);

  useEffect(() => {
    if (!job || ["completed", "failed", "canceled"].includes(job.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.getOdmJob(projectId, job.id);
        setJob(next);
        setBusy(
          next.status === "completed"
            ? ""
            : `${next.message || "Procesando vuelo…"} (${Math.round(next.progress)}%)`,
        );
        if (next.status === "completed") {
          await load();
          setVisible((v) =>
            next.sensor === "ms" ? { ...v, multispectral: true } : { ...v, orthomosaic: true },
          );
          setShowFlight(true);
          setBusy("");
          setError("");
        }
        if (next.status === "failed") {
          setShowFlight(true);
          setBusy("");
          setError(
            `Falló a los ${formatElapsed(jobElapsedSeconds(next))}. ${next.message || "Error al procesar el vuelo"}`,
          );
        }
        if (next.status === "canceled") {
          setBusy("");
        }
      } catch {
        /* keep polling */
      }
    }, 4000);
    return () => window.clearInterval(timer);
  }, [job?.id, job?.status, load, projectId]);

  useEffect(() => {
    const jobRunning = Boolean(job && !["completed", "failed", "canceled"].includes(job.status));
    if (!jobRunning && indexStartedAt == null) return;
    const id = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(id);
  }, [job?.id, job?.status, indexStartedAt]);

  useEffect(() => {
    if (draftGeom) {
      setTab("anotaciones");
      setSheet("inspect");
    }
  }, [draftGeom]);

  useEffect(() => {
    if (showFlight || showIndex) setSheet("layers");
  }, [showFlight, showIndex]);

  const boundaryId = zones.find((z) => z.role === "boundary")?.id;
  const exclusionKey = zones
    .filter((z) => z.role === "exclusion")
    .map((z) => z.id)
    .join(",");
  const activeLayer = activeKind ? layerByKind[activeKind] : undefined;

  useEffect(() => {
    if (!activeLayer) return;
    setVariRange([activeLayer.value_min, activeLayer.value_max]);
  }, [activeKind, activeLayer?.id, activeLayer?.value_min, activeLayer?.value_max]);

  useEffect(() => {
    if (!activeKind) return;
    const timer = window.setTimeout(() => {
      api
        .histogram(projectId, activeKind, variRange[0], variRange[1])
        .then(setHistogram)
        .catch(() => undefined);
    }, 250);
    return () => window.clearTimeout(timer);
  }, [projectId, activeKind, boundaryId, exclusionKey, cultivo?.buffer_m, variRange]);

  async function rename(name: string) {
    const updated = await api.updateProject(projectId, { name });
    setProject((p) => (p ? { ...p, name: updated.name } : p));
  }

  async function upload(file: File, kind: "orthomosaic" | "dsm") {
    setBusy(kind === "orthomosaic" ? "Importando ortomosaico…" : "Importando DSM…");
    setError("");
    try {
      await api.uploadRaster(projectId, file, kind);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al importar");
    } finally {
      setBusy("");
    }
  }

  async function sample() {
    setBusy("Generando mosaico de prueba…");
    try {
      await api.createSample(projectId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error");
    } finally {
      setBusy("");
    }
  }

  function onPickFiles(list: FileList | null) {
    const files = list ? Array.from(list) : [];
    setFlightFiles(files);
    setSelectedIncoming("");
  }

  async function startFlight() {
    setError("");
    setBusy("Enviando vuelo a NodeODM…");
    try {
      const created = await api.startOdmJob(projectId, {
        preset,
        sensor,
        files: selectedIncoming ? [] : flightFiles,
        incoming: selectedIncoming || undefined,
      });
      setJob(created);
      setShowFlight(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo iniciar el vuelo");
      setBusy("");
    }
  }

  async function cancelFlight() {
    if (!job) return;
    const next = await api.cancelOdmJob(projectId, job.id);
    setJob(next);
    setBusy("");
  }

  async function generateIndex() {
    const indices = [
      ...(wantVari ? ["vari" as const] : []),
      ...(wantTgi ? ["tgi" as const] : []),
      ...(wantNdvi ? ["ndvi" as const] : []),
      ...(wantNdre ? ["ndre" as const] : []),
    ];
    if (!indices.length) return;
    const labels = INDEX_LABELS;
    setIndexStartedAt(Date.now());
    setClock(Date.now());
    try {
      for (let i = 0; i < indices.length; i++) {
        const kind = indices[i];
        setBusy(`${labels[kind] || kind}, ${i + 1} de ${indices.length}`);
        await api.generateIndices(projectId, [kind]);
      }
      await load();
      const last = indices[indices.length - 1];
      setZoneKind(last);
      setVisible((v) => {
        const next = { ...v, vari: false, tgi: false, ndvi: false, ndre: false };
        next[last] = true;
        return next;
      });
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

  async function persistDraft(role: "annotation" | "boundary" | "exclusion") {
    if (!draftGeom) return;
    const isLote = role === "boundary";
    const isExclusion = role === "exclusion";
    const zone = await api.createZone(projectId, {
      name: isLote && (draftName === "ÁREA" || draftName === "CÍRCULO") ? "LOTE" : isExclusion ? "EXCLUSIÓN" : draftName,
      role,
      color: isLote ? "#ffffff" : isExclusion ? "#f97316" : draftColor,
      description: isExclusion ? "Fuera del cultivo" : draftDesc,
      geojson: draftGeom,
    });
    setZones((list) => {
      const next = isLote ? list.map((z) => (z.role === "boundary" ? { ...z, role: "annotation" as const } : z)) : list;
      return [...next.filter((z) => z.id !== zone.id), zone];
    });
    setDraftGeom(null);
    setDraftName("ÁREA");
    setDraftDesc("");
    setTool("pan");
    setSelectedZoneId(zone.id);
    setTab(isExclusion ? "cultivo" : "anotaciones");
    if (activeKind) {
      const s = await api.zoneStats(projectId, zone.id, activeKind);
      setStats((prev) => ({ ...prev, [zone.id]: s }));
    }
  }

  async function saveDraft() {
    await persistDraft(draftRole);
    setDraftRole("annotation");
  }

  async function saveLote() {
    setDraftRole("annotation");
    await persistDraft("boundary");
  }

  async function saveFieldName(name: string) {
    setError("");
    try {
      await api.updateProject(projectId, { field_name: name });
      setCultivo(await api.cultivo(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar el lote");
    }
  }

  async function saveDoseProduct(data: { dose_product: string; dose_unit: "kg" | "L"; dose_price: number | null }) {
    setError("");
    try {
      await api.updateProject(projectId, data);
      setCultivo(await api.cultivo(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar el producto");
    }
  }

  async function saveBuffer(meters: number) {
    setError("");
    try {
      await api.updateProject(projectId, { buffer_m: meters });
      setCultivo(await api.cultivo(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar el margen");
    }
  }

  async function measureCanopy() {
    setBusy("Midiendo canopia…");
    setError("");
    try {
      setCultivo(await api.measureCanopy(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo medir la canopia");
    } finally {
      setBusy("");
    }
  }

  async function refreshSeries() {
    setBusy("Armando la curva del lote…");
    setError("");
    try {
      setCultivo(await api.refreshSeries(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo armar la curva");
    } finally {
      setBusy("");
    }
  }

  async function compareFlight(otherId: string, kind: "ndvi" | "ndre") {
    setBusy(kind === "ndre" ? "Comparando NDRE…" : "Comparando NDVI…");
    setError("");
    try {
      const crop = await api.compareFlights(projectId, otherId, kind);
      setCultivo(crop);
      await load();
      setVisible((v) => ({ ...v, difference: true }));
      setTab("cultivo");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo comparar");
    } finally {
      setBusy("");
    }
  }

  async function saveDose(zoneId: string, dose: number) {
    try {
      const zone = await api.updateZone(projectId, zoneId, { dose });
      setZones((list) => list.map((item) => (item.id === zone.id ? zone : item)));
      setCultivo(await api.cultivo(projectId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo guardar la dosis");
    }
  }

  async function exportVra() {
    setBusy("Armando Shapefile…");
    setError("");
    try {
      const blob = await api.exportVra(projectId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${project?.name || "dosis"}_dosis.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo exportar la dosis");
    } finally {
      setBusy("");
    }
  }

  async function suggestSamples(perZone: number) {
    setBusy("Buscando puntos de muestreo…");
    setError("");
    try {
      setSamples(await api.samplePoints(projectId, perZone));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudieron armar los puntos");
    } finally {
      setBusy("");
    }
  }

  async function downloadSamples(perZone: number, format: "kml" | "gpx") {
    setError("");
    try {
      const blob = await api.sampleFile(projectId, perZone, format);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${project?.name || "lote"}_muestreo.${format}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudieron bajar los puntos");
    }
  }

  function startExclusion() {
    setDraftRole("exclusion");
    setDraftName("EXCLUSIÓN");
    setTool("polygon");
    setSheet(null);
  }

  async function importLote(file: File) {
    setBusy("Importando lote…");
    setError("");
    try {
      const zone = await api.importBoundary(projectId, file);
      setZones((list) => [...list.filter((z) => z.role !== "boundary"), zone]);
      setSelectedZoneId(zone.id);
      setTab("anotaciones");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo importar el lote");
    } finally {
      setBusy("");
    }
  }

  async function exportZones() {
    try {
      const fc = await api.exportZones(projectId);
      const blob = new Blob([JSON.stringify(fc, null, 2)], { type: "application/geo+json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${project?.name || "lote"}.geojson`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo exportar");
    }
  }

  async function promoteBoundary(id: string) {
    const zone = await api.setBoundary(projectId, id);
    setZones((list) => list.map((item) => (item.id === zone.id ? zone : item.role === "boundary" ? { ...item, role: "annotation" } : item)));
    setSelectedZoneId(zone.id);
  }

  async function detectLote() {
    if (!activeKind) {
      setError("Prendé un índice en Capas.");
      return;
    }
    const kind = activeKind;
    setBusy("Detectando lote…");
    setError("");
    try {
      const zone = await api.autoBoundary(projectId, kind);
      setZones((list) => [...list.filter((z) => z.role !== "boundary"), zone]);
      setSelectedZoneId(zone.id);
      setTab("anotaciones");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo detectar el lote");
    } finally {
      setBusy("");
    }
  }

  async function generateReading(recipe: "barbecho" | "pastizal" | "papa") {
    setBusy("Generando lectura…");
    setError("");
    try {
      const created = await api.readingZones(projectId, recipe);
      setZones((list) => [...list.filter((z) => z.role !== "vari_class"), ...created]);
      setZoneKind("vari");
      setVisible((v) => ({ ...v, vari: true }));
      setTab("anotaciones");
      if (layerByKind.vari) {
        const next: Record<string, ZoneStats> = {};
        await Promise.all(
          created.map(async (zone) => {
            next[zone.id] = await api.zoneStats(projectId, zone.id, "vari");
          }),
        );
        setStats((prev) => ({ ...prev, ...next }));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo generar la lectura");
    } finally {
      setBusy("");
    }
  }

  async function generateVariZones() {
    if (!activeKind) {
      setError("Prendé un índice en Capas.");
      return;
    }
    const kind = activeKind;
    setBusy(`Generando zonas ${INDEX_LABELS[kind]}…`);
    setError("");
    try {
      const created = await api.autoVariZones(projectId, kind);
      setZones((list) => [...list.filter((z) => z.role !== "vari_class"), ...created]);
      setVisible((v) => ({ ...v, [kind]: true }));
      setTab("anotaciones");
      const next: Record<string, ZoneStats> = {};
      await Promise.all(
        created.map(async (zone) => {
          next[zone.id] = await api.zoneStats(projectId, zone.id, kind);
        }),
      );
      setStats((prev) => ({ ...prev, ...next }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudieron generar las zonas");
    } finally {
      setBusy("");
    }
  }

  async function removeZone(id: string) {
    await api.deleteZone(projectId, id);
    setZones((list) => list.filter((z) => z.id !== id));
    if (selectedZoneId === id) setSelectedZoneId(null);
  }

  async function updateZoneGeom(id: string, geom: GeoJSON.Polygon) {
    const zone = await api.updateZone(projectId, id, { geojson: geom });
    setZones((list) => list.map((item) => (item.id === id ? zone : item)));
    if (activeKind) {
      const s = await api.zoneStats(projectId, zone.id, activeKind);
      setStats((prev) => ({ ...prev, [zone.id]: s }));
    }
  }

  async function exportPdf() {
    setBusy("Generando PDF…");
    try {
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
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${project?.name || "informe"}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error PDF");
    } finally {
      setBusy("");
    }
  }

  const draftArea = draftGeom
    ? geodesicAreaM2(draftGeom.coordinates[0] as [number, number][])
    : 0;
  const draftRadius = draftGeom
    ? ringRadiusM(draftGeom.coordinates[0] as [number, number][])
    : 0;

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

      {busy && (
        <div className="flex items-center justify-between bg-sky-950/80 px-4 py-1.5 text-xs text-sky-100">
          <span>{busy}</span>
          <span className="tabular-nums text-sky-300">
            {indexStartedAt != null
              ? formatElapsed((clock - indexStartedAt) / 1000)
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
          <button className="underline" onClick={() => setError("")}>
            cerrar
          </button>
        </div>
      )}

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
          showFlight={showFlight}
          setShowFlight={setShowFlight}
          odm={odm}
          incoming={incoming}
          preset={preset}
          setPreset={setPreset}
          sensor={sensor}
          setSensor={setSensor}
          selectedIncoming={selectedIncoming}
          setSelectedIncoming={setSelectedIncoming}
          fileLabel={
            selectedIncoming
              ? `Carpeta ${selectedIncoming}`
              : flightFiles.length
                ? `${flightFiles.length} archivos`
                : ""
          }
          onPickFiles={onPickFiles}
          onStartFlight={startFlight}
          job={job}
          onCancelJob={cancelFlight}
          canEdit={canEdit}
        />
        </div>

        <div className="relative min-h-0 min-w-0 flex-1">
          <DrawToolbar
            tool={tool}
            canEdit={canEdit}
            setTool={(next) => {
              setTool(next);
              if (next === "circle" && draftName === "ÁREA") setDraftName("CÍRCULO");
            }}
          />
          {tool === "circle" && draftGeom && (
            <div className="pointer-events-none absolute left-3 top-12 z-10 rounded-md border border-ink-600 bg-ink-800/95 px-2 py-1 text-[11px] text-zinc-200">
              Radio {draftRadius.toFixed(1)} m
            </div>
          )}
          <MapCanvas
            ref={mapRef}
            layers={layers}
            zones={zones}
            visible={visible}
            opacity={opacity}
            tool={tool}
            selectedZoneId={selectedZoneId}
            onSelectZone={setSelectedZoneId}
            draftGeom={draftGeom}
            onDraft={setDraftGeom}
            onCancelDraft={() => {
              setDraftGeom(null);
              setTool("pan");
            }}
            onUpdateZone={updateZoneGeom}
            variRange={variRange}
            indexKind={activeKind}
            colormap={colormap}
            solid={solid}
            equalize={equalize}
            histogram={histogram}
            curtain={curtain}
            samples={samples}
          />
          {!layerByKind.orthomosaic && (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <div className="pointer-events-auto rounded-xl border border-ink-600 bg-ink-800/95 p-6 text-center">
                <p className="text-sm">
                  {canEdit
                    ? "Importá un GeoTIFF, procesá un vuelo o usá una muestra."
                    : "Este proyecto todavía no tiene ortomosaico."}
                </p>
                {canEdit && (
                  <div className="mt-4 flex flex-wrap justify-center gap-2">
                    <button
                      onClick={() => setShowFlight(true)}
                      className="rounded-md bg-sky-600 px-3 py-1.5 text-xs font-medium"
                    >
                      Procesar vuelo
                    </button>
                    <label className="cursor-pointer rounded-md bg-white px-3 py-1.5 text-xs font-medium text-ink-900">
                      Subir ortomosaico
                      <input
                        type="file"
                        accept=".tif,.tiff"
                        hidden
                        onChange={(e) => e.target.files?.[0] && upload(e.target.files[0], "orthomosaic")}
                      />
                    </label>
                    <button
                      onClick={sample}
                      className="rounded-md border border-ink-500 px-3 py-1.5 text-xs"
                    >
                      Mosaico de prueba
                    </button>
                  </div>
                )}
              </div>
            </div>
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
          selectedZoneId={selectedZoneId}
          setSelectedZoneId={setSelectedZoneId}
          opacity={opacity}
          setOpacity={setOpacity}
          histogram={histogram}
          variRange={variRange}
          setVariRange={setVariRange}
          colormap={colormap}
          setColormap={setColormap}
          solid={solid}
          setSolid={setSolid}
          equalize={equalize}
          setEqualize={setEqualize}
          stats={stats}
          onDeleteZone={removeZone}
          notes={notes}
          setNotes={setNotes}
          onExport={exportPdf}
          draftGeom={draftGeom}
          draftName={draftName}
          setDraftName={setDraftName}
          draftColor={draftColor}
          setDraftColor={setDraftColor}
          draftDesc={draftDesc}
          setDraftDesc={setDraftDesc}
          draftArea={draftArea}
          draftRadius={tool === "circle" ? draftRadius : 0}
          weatherSky={weatherSky}
          setWeatherSky={setWeatherSky}
          reportSamples={reportSamples}
          setReportSamples={setReportSamples}
          onSaveDraft={saveDraft}
          onSaveLote={saveLote}
          onCancelDraft={() => {
            setDraftGeom(null);
            setTool("pan");
          }}
          onAutoZones={generateVariZones}
          zoneKind={activeKind}
          onDetectLote={detectLote}
          onReading={generateReading}
          onImportLote={importLote}
          onExportZones={exportZones}
          onPromoteBoundary={promoteBoundary}
          cultivoPanel={
            <CultivoPanel
              projectId={projectId}
              cultivo={cultivo}
              canEdit={canEdit}
              busy={Boolean(busy)}
              curtain={curtain}
              setCurtain={setCurtain}
              onBuffer={saveBuffer}
              onField={saveFieldName}
              onCanopy={measureCanopy}
              onSeries={refreshSeries}
              onCompare={compareFlight}
              onDose={saveDose}
              onDoseProduct={saveDoseProduct}
              onExport={exportVra}
              samples={samples}
              onSuggestSamples={suggestSamples}
              onDownloadSamples={downloadSamples}
              onClearSamples={() => setSamples([])}
              onExclude={startExclusion}
            />
          }
          autoBusy={Boolean(busy)}
          canEdit={canEdit}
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

function DrawToolbar({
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
