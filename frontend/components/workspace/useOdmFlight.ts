import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { formatElapsed, jobElapsedSeconds } from "@/lib/time";
import type { IncomingFolder, OdmJob, OdmStatus, Sensor } from "@/lib/types";

const DONE = ["completed", "failed", "canceled"];

/** El cosido en NodeODM: estado del motor, carpetas del Depósito y el trabajo en curso. */
export function useOdmFlight({
  projectId,
  setBusy,
  setError,
  onCompleted,
}: {
  projectId: string;
  setBusy: (s: string) => void;
  setError: (s: string) => void;
  onCompleted: (job: OdmJob) => Promise<void>;
}) {
  const [showFlight, setShowFlight] = useState(false);
  const [odm, setOdm] = useState<OdmStatus | null>(null);
  const [incoming, setIncoming] = useState<IncomingFolder[]>([]);
  const [preset, setPreset] = useState("rapido");
  const [sensor, setSensor] = useState<Sensor>("rgb");
  const [selectedIncoming, setSelectedIncoming] = useState("");
  const [flightFiles, setFlightFiles] = useState<File[]>([]);
  const [job, setJob] = useState<OdmJob | null>(null);

  const failed = (j: OdmJob) =>
    `Falló a los ${formatElapsed(jobElapsedSeconds(j))}. ${j.message || "Error al procesar el vuelo"}`;

  useEffect(() => {
    api
      .listOdmJobs(projectId)
      .then((jobs) => {
        const latest = jobs[0] || null;
        setJob(latest);
        if (latest?.status === "failed") {
          setShowFlight(true);
          setError(failed(latest));
        }
      })
      .catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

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
    if (!job || DONE.includes(job.status)) return;
    const timer = window.setInterval(async () => {
      try {
        const next = await api.getOdmJob(projectId, job.id);
        setJob(next);
        setBusy(next.status === "completed" ? "" : `${next.message || "Procesando vuelo…"} (${Math.round(next.progress)}%)`);
        if (next.status === "completed") {
          await onCompleted(next);
          setShowFlight(true);
          setBusy("");
          setError("");
        }
        if (next.status === "failed") {
          setShowFlight(true);
          setBusy("");
          setError(failed(next));
        }
        if (next.status === "canceled") setBusy("");
      } catch {
        /* sigue consultando */
      }
    }, 4000);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job?.id, job?.status, projectId]);

  function pickFiles(list: FileList | null) {
    setFlightFiles(list ? Array.from(list) : []);
    setSelectedIncoming("");
  }

  async function start() {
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

  async function cancel() {
    if (!job) return;
    setJob(await api.cancelOdmJob(projectId, job.id));
    setBusy("");
  }

  const fileLabel = selectedIncoming
    ? `Carpeta ${selectedIncoming}`
    : flightFiles.length
      ? `${flightFiles.length} archivos`
      : "";

  return {
    showFlight,
    setShowFlight,
    odm,
    incoming,
    preset,
    setPreset,
    sensor,
    setSensor,
    selectedIncoming,
    setSelectedIncoming,
    fileLabel,
    job,
    running: Boolean(job && !DONE.includes(job.status)),
    pickFiles,
    start,
    cancel,
  };
}
