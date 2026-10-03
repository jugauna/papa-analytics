import { useState } from "react";
import { api } from "@/lib/api";
import { saveBlob } from "@/lib/download";
import type { Cultivo, SamplePoint, Zone } from "@/lib/types";
import type { Run } from "./useStatus";

type DoseProduct = { dose_product: string; dose_unit: "kg" | "L"; dose_price: number | null };

/** Pestaña Cultivo: lote, cabecera, canopia, curva, comparación, dosis con su costo y muestreo. */
export function useCultivo({
  projectId,
  projectName,
  run,
  onZone,
  onCompared,
}: {
  projectId: string;
  projectName: string;
  run: Run;
  onZone: (zone: Zone) => void;
  onCompared: () => Promise<void>;
}) {
  const [cultivo, setCultivo] = useState<Cultivo | null>(null);
  const [curtain, setCurtain] = useState(0.75);
  const [samples, setSamples] = useState<SamplePoint[]>([]);

  const reload = async () => setCultivo(await api.cultivo(projectId));

  return {
    cultivo,
    setCultivo,
    reload,
    curtain,
    setCurtain,
    samples,
    clearSamples: () => setSamples([]),
    saveField: (name: string) =>
      run("", async () => {
        await api.updateProject(projectId, { field_name: name });
        await reload();
      }, "No se pudo guardar el lote"),
    saveBuffer: (meters: number) =>
      run("", async () => {
        await api.updateProject(projectId, { buffer_m: meters });
        await reload();
      }, "No se pudo guardar el margen"),
    saveDoseProduct: (data: DoseProduct) =>
      run("", async () => {
        await api.updateProject(projectId, data);
        await reload();
      }, "No se pudo guardar el producto"),
    saveDose: (zoneId: string, dose: number) =>
      run("", async () => {
        onZone(await api.updateZone(projectId, zoneId, { dose }));
        await reload();
      }, "No se pudo guardar la dosis"),
    measureCanopy: () =>
      run("Midiendo canopia…", async () => setCultivo(await api.measureCanopy(projectId)), "No se pudo medir la canopia"),
    refreshSeries: () =>
      run("Armando la curva del lote…", async () => setCultivo(await api.refreshSeries(projectId)), "No se pudo armar la curva"),
    compare: (otherId: string, kind: "ndvi" | "ndre") =>
      run(kind === "ndre" ? "Comparando NDRE…" : "Comparando NDVI…", async () => {
        setCultivo(await api.compareFlights(projectId, otherId, kind));
        await onCompared();
      }, "No se pudo comparar"),
    exportVra: () =>
      run("Armando Shapefile…", async () => saveBlob(await api.exportVra(projectId), `${projectName || "dosis"}_dosis.zip`), "No se pudo exportar la dosis"),
    suggestSamples: (perZone: number) =>
      run("Buscando puntos de muestreo…", async () => setSamples(await api.samplePoints(projectId, perZone)), "No se pudieron armar los puntos"),
    downloadSamples: (perZone: number, format: "kml" | "gpx") =>
      run("", async () => saveBlob(await api.sampleFile(projectId, perZone, format), `${projectName || "lote"}_muestreo.${format}`), "No se pudieron bajar los puntos"),
  };
}
