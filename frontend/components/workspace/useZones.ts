import { useState } from "react";
import { api } from "@/lib/api";
import { saveJson } from "@/lib/download";
import type { DrawTool, Zone, ZoneStats } from "@/lib/types";
import type { IndexKind, Reading, Tab } from "../map/inspector/shared";
import type { Run } from "./useStatus";

const LABELS: Record<IndexKind, string> = { vari: "VARI", tgi: "TGI", ndvi: "NDVI", ndre: "NDRE" };

type DraftRole = "annotation" | "exclusion";

/** Zonas del proyecto, el área que se está dibujando y las acciones que las crean o cambian. */
export function useZones({
  projectId,
  projectName,
  activeKind,
  hasVari,
  run,
  ui,
}: {
  projectId: string;
  projectName: string;
  activeKind: IndexKind | null;
  hasVari: boolean;
  run: Run;
  ui: {
    setTab: (tab: Tab) => void;
    setTool: (tool: DrawTool) => void;
    closeSheet: () => void;
    showIndex: (kind: IndexKind) => void;
    setError: (message: string) => void;
  };
}) {
  const [zones, setZones] = useState<Zone[]>([]);
  const [stats, setStats] = useState<Record<string, ZoneStats>>({});
  const [selectedZoneId, setSelectedZoneId] = useState<string | null>(null);
  const [draftGeom, setDraftGeom] = useState<GeoJSON.Polygon | null>(null);
  const [draftName, setDraftName] = useState("ÁREA");
  const [draftColor, setDraftColor] = useState("#f472b6");
  const [draftDesc, setDraftDesc] = useState("");
  const [draftRole, setDraftRole] = useState<DraftRole>("annotation");

  const replaceBoundary = (zone: Zone) =>
    setZones((list) => [...list.filter((z) => z.role !== "boundary"), zone]);
  const replaceClasses = (created: Zone[]) =>
    setZones((list) => [...list.filter((z) => z.role !== "vari_class"), ...created]);

  async function statsFor(created: Zone[], kind: IndexKind) {
    const next: Record<string, ZoneStats> = {};
    await Promise.all(
      created.map(async (zone) => {
        next[zone.id] = await api.zoneStats(projectId, zone.id, kind);
      }),
    );
    setStats((prev) => ({ ...prev, ...next }));
  }

  function cancelDraft() {
    setDraftGeom(null);
    ui.setTool("pan");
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
    ui.setTool("pan");
    setSelectedZoneId(zone.id);
    ui.setTab(isExclusion ? "cultivo" : "anotaciones");
    if (activeKind) await statsFor([zone], activeKind);
  }

  function needIndex(): IndexKind | null {
    if (!activeKind) ui.setError("Prendé un índice en Capas.");
    return activeKind;
  }

  return {
    zones,
    setZones,
    stats,
    selectedZoneId,
    setSelectedZoneId,
    draft: {
      geom: draftGeom,
      setGeom: setDraftGeom,
      name: draftName,
      setName: setDraftName,
      color: draftColor,
      setColor: setDraftColor,
      desc: draftDesc,
      setDesc: setDraftDesc,
      cancel: cancelDraft,
    },
    saveDraft: async () => {
      await persistDraft(draftRole);
      setDraftRole("annotation");
    },
    saveLote: async () => {
      setDraftRole("annotation");
      await persistDraft("boundary");
    },
    startExclusion: () => {
      setDraftRole("exclusion");
      setDraftName("EXCLUSIÓN");
      ui.setTool("polygon");
      ui.closeSheet();
    },
    importLote: (file: File) =>
      run("Importando lote…", async () => {
        const zone = await api.importBoundary(projectId, file);
        replaceBoundary(zone);
        setSelectedZoneId(zone.id);
        ui.setTab("anotaciones");
      }, "No se pudo importar el lote"),
    exportZones: () =>
      run("", async () => saveJson(await api.exportZones(projectId), `${projectName || "lote"}.geojson`, "application/geo+json"), "No se pudo exportar"),
    promoteBoundary: async (id: string) => {
      const zone = await api.setBoundary(projectId, id);
      setZones((list) =>
        list.map((item) => (item.id === zone.id ? zone : item.role === "boundary" ? { ...item, role: "annotation" } : item)),
      );
      setSelectedZoneId(zone.id);
    },
    detectLote: () => {
      const kind = needIndex();
      if (!kind) return;
      return run("Detectando lote…", async () => {
        const zone = await api.autoBoundary(projectId, kind);
        replaceBoundary(zone);
        setSelectedZoneId(zone.id);
        ui.setTab("anotaciones");
      }, "No se pudo detectar el lote");
    },
    generateReading: (recipe: Reading) =>
      run("Generando lectura…", async () => {
        const created = await api.readingZones(projectId, recipe);
        replaceClasses(created);
        ui.showIndex("vari");
        ui.setTab("anotaciones");
        if (hasVari) await statsFor(created, "vari");
      }, "No se pudo generar la lectura"),
    generateIndexZones: () => {
      const kind = needIndex();
      if (!kind) return;
      return run(`Generando zonas ${LABELS[kind]}…`, async () => {
        const created = await api.autoVariZones(projectId, kind);
        replaceClasses(created);
        ui.showIndex(kind);
        ui.setTab("anotaciones");
        await statsFor(created, kind);
      }, "No se pudieron generar las zonas");
    },
    removeZone: async (id: string) => {
      await api.deleteZone(projectId, id);
      setZones((list) => list.filter((z) => z.id !== id));
      if (selectedZoneId === id) setSelectedZoneId(null);
    },
    updateZoneGeom: async (id: string, geom: GeoJSON.Polygon) => {
      const zone = await api.updateZone(projectId, id, { geojson: geom });
      setZones((list) => list.map((item) => (item.id === id ? zone : item)));
      if (activeKind) await statsFor([zone], activeKind);
    },
    replaceZone: (zone: Zone) => setZones((list) => list.map((item) => (item.id === zone.id ? zone : item))),
  };
}
