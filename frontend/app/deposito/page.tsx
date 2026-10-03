"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppHeader } from "@/components/AppHeader";
import { api } from "@/lib/api";
import type { AuthUser, DepositoFile, DepositoFlight } from "@/lib/types";

function todaySlug() {
  return new Date().toISOString().slice(0, 10);
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  if (value < 1024 * 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`;
  return `${(value / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export default function DepositoPage() {
  const router = useRouter();
  const [user, setUser] = useState<AuthUser | null>(null);
  const [flights, setFlights] = useState<DepositoFlight[]>([]);
  const [files, setFiles] = useState<DepositoFile[]>([]);
  const [name, setName] = useState(todaySlug());
  const [selected, setSelected] = useState("");
  const [percent, setPercent] = useState(0);
  const [currentName, setCurrentName] = useState("");
  const [busy, setBusy] = useState(false);
  const [doneMessage, setDoneMessage] = useState("");
  const [error, setError] = useState("");
  const [pendingDelete, setPendingDelete] = useState<DepositoFlight | null>(null);
  const [confirmName, setConfirmName] = useState("");
  const [deleting, setDeleting] = useState(false);

  const canEdit = user?.role === "admin" || user?.role === "editor";
  const canAdmin = user?.role === "admin";
  const selectedFlight = flights.find((row) => row.name === selected);
  const selectedHasFiles = (selectedFlight?.files ?? files.length) > 0;

  async function loadFlights() {
    const rows = await api.listDeposito();
    setFlights(rows);
    return rows;
  }

  async function loadFiles(flightName: string) {
    if (!flightName) {
      setFiles([]);
      return;
    }
    const detail = await api.getDepositoFlight(flightName);
    setFiles(detail.files);
    setFlights((prev) =>
      prev.map((row) => (row.name === detail.flight.name ? detail.flight : row)),
    );
  }

  async function load() {
    try {
      const me = await api.me();
      setUser(me);
      const rows = await loadFlights();
      if (selected) await loadFiles(selected);
      else if (rows[0]) {
        setSelected(rows[0].name);
        await loadFiles(rows[0].name);
      }
    } catch {
      router.replace("/login");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function selectFlight(flightName: string) {
    setSelected(flightName);
    setDoneMessage("");
    try {
      await loadFiles(flightName);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo leer el vuelo");
    }
  }

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setDoneMessage("");
    try {
      const slug = name.trim().replace(/\s+/g, "-");
      const flight = await api.createDepositoFlight(slug);
      setName(todaySlug());
      await loadFlights();
      await selectFlight(flight.name);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear el vuelo");
    }
  }

  async function upload(list: FileList | null) {
    if (!list?.length) return;
    const target = selected || (await ensureFlight());
    if (!target) return;
    const chosen = Array.from(list);
    setBusy(true);
    setError("");
    setDoneMessage("");
    setPercent(0);
    let uploaded = 0;
    let skipped = 0;
    let bytes = 0;
    try {
      for (let index = 0; index < chosen.length; index += 1) {
        const file = chosen[index];
        setCurrentName(file.name);
        const result = await api.uploadDepositoFile(target, file, (ratio) => {
          setPercent(((index + ratio) / chosen.length) * 100);
        });
        if (result.skipped) skipped += 1;
        else uploaded += 1;
        bytes += result.bytes;
        setPercent(((index + 1) / chosen.length) * 100);
      }
      await loadFlights();
      await loadFiles(target);
      const parts = [`Subida completada: ${chosen.length} archivo${chosen.length === 1 ? "" : "s"}`];
      if (uploaded) parts.push(`${uploaded} nuevo${uploaded === 1 ? "" : "s"}`);
      if (skipped) parts.push(`${skipped} ya estaba${skipped === 1 ? "" : "n"}`);
      parts.push(formatBytes(bytes));
      setDoneMessage(`${parts.join(" · ")} en ${target}`);
      setCurrentName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falló la subida");
    } finally {
      setBusy(false);
    }
  }

  function openDelete(flight: DepositoFlight) {
    setError("");
    setDoneMessage("");
    setConfirmName("");
    setPendingDelete(flight);
  }

  async function confirmDelete() {
    if (!pendingDelete || confirmName !== pendingDelete.name) return;
    setDeleting(true);
    setError("");
    try {
      const result = await api.deleteDepositoFlight(pendingDelete.name);
      const next = flights.filter((row) => row.name !== result.name);
      setFlights(next);
      if (selected === result.name) {
        const fallback = next[0]?.name || "";
        setSelected(fallback);
        setFiles([]);
        if (fallback) await loadFiles(fallback);
      }
      setPendingDelete(null);
      setConfirmName("");
      setDoneMessage(`Se borró el vuelo ${result.name} (${formatBytes(result.bytes)}). Los mosaicos y proyectos no se tocaron.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo borrar el vuelo");
    } finally {
      setDeleting(false);
    }
  }

  async function ensureFlight() {
    const slug = (name.trim() || todaySlug()).replace(/\s+/g, "-");
    try {
      const flight = await api.createDepositoFlight(slug);
      await loadFlights();
      await selectFlight(flight.name);
      return flight.name;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Creá un vuelo primero");
      return "";
    }
  }

  if (!user) {
    return (
      <div className="flex h-dvh items-center justify-center bg-ink-900 text-sm text-zinc-400">
        Cargando…
      </div>
    );
  }

  return (
    <div className="min-h-dvh bg-ink-900">
      <AppHeader user={user} current="deposito" />

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        <p className="mb-4 text-sm text-zinc-500">
          Creá una carpeta con fecha y lote, después subí las fotos sueltas (no un ZIP). Cada JPEG
          entra por HTTPS. Si se corta, al repetir saltea las que ya están.
        </p>

        {error && <p className="mb-4 text-sm text-red-300">{error}</p>}
        {doneMessage && !busy && (
          <p className="mb-4 rounded-md border border-emerald-800 bg-emerald-950/50 px-3 py-2 text-sm text-emerald-200">
            {doneMessage}
          </p>
        )}

        <div className="grid items-start gap-4 lg:grid-cols-[18rem_minmax(0,1fr)]">
          <div className="space-y-4">
            {canEdit && (
              <form onSubmit={create} className="rounded-xl border border-ink-700 bg-ink-850 p-3">
                <div className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">
                  Nueva carpeta
                </div>
                <input
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="2026-09-18_2-ruta"
                  className="h-9 w-full rounded-md border border-ink-600 bg-ink-800 px-3 text-sm outline-none focus:border-zinc-400"
                />
                <button className="mt-2 h-9 w-full rounded-md bg-white text-sm font-medium text-ink-900">
                  Crear
                </button>
              </form>
            )}
          <aside className="overflow-hidden rounded-xl border border-ink-700 bg-ink-850">
            <div className="border-b border-ink-700 px-3 py-2 text-xs font-medium uppercase tracking-wide text-zinc-500">
              Carpetas
            </div>
            <div className="max-h-[70vh] space-y-1 overflow-auto p-2">
              {flights.length === 0 && (
                <p className="px-2 py-3 text-sm text-zinc-500">Todavía no hay vuelos en el Depósito.</p>
              )}
              {flights.map((flight) => (
                <button
                  key={flight.name}
                  type="button"
                  onClick={() => selectFlight(flight.name)}
                  className={`w-full rounded-lg border px-3 py-2 text-left text-sm ${
                    selected === flight.name
                      ? "border-emerald-500 bg-emerald-950/40"
                      : "border-transparent hover:border-ink-500 hover:bg-ink-800"
                  }`}
                >
                  <div className="truncate font-medium">{flight.name}</div>
                  <div className="text-[11px] text-zinc-500">
                    {flight.ms > 0
                      ? `${flight.rgb} RGB · ${flight.ms} multiespectrales`
                      : `${flight.images} fotos`}{" "}
                    · {formatBytes(flight.bytes)}
                    {flight.mosaicos ? ` · ${flight.mosaicos} mosaicos` : ""}
                  </div>
                </button>
              ))}
            </div>
          </aside>
          </div>

          <section className="min-w-0 rounded-xl border border-ink-700 bg-ink-850">
            <div className="flex items-center justify-between gap-3 border-b border-ink-700 px-4 py-3">
              <div className="min-w-0">
                <div className="text-xs font-medium uppercase tracking-wide text-zinc-500">Archivos</div>
                <div className="truncate text-sm font-medium">
                  {selected || "Elegí una carpeta"}
                </div>
              </div>
              {canAdmin && selectedFlight && (
                <button
                  type="button"
                  onClick={() => openDelete(selectedFlight)}
                  className="shrink-0 rounded-md px-2 py-1 text-[11px] text-red-300 hover:bg-red-950/60"
                >
                  Eliminar
                </button>
              )}
            </div>

            <div className="p-4">
              {canEdit && (
                <label className="mb-4 block cursor-pointer rounded-xl border border-dashed border-ink-600 bg-ink-800 px-4 py-8 text-center text-sm text-zinc-300">
                  {busy
                    ? `Subiendo ${currentName || "archivo"}…`
                    : selected
                      ? selectedHasFiles
                        ? `Continuar subiendo archivos a ${selected}`
                        : "Carpeta elegida para subir archivos"
                      : "Elegí una carpeta y después las fotos"}
                  <input
                    type="file"
                    multiple
                    className="hidden"
                    disabled={busy}
                    onChange={(e) => {
                      upload(e.target.files);
                      e.target.value = "";
                    }}
                  />
                </label>
              )}

              {(busy || percent > 0) && (
                <div className="mb-4">
                  <div className="mb-1 flex items-center justify-between text-xs text-zinc-400">
                    <span>{busy ? currentName || "Subiendo…" : "Progreso"}</span>
                    <span className="tabular-nums">{Math.round(percent)}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-ink-700">
                    <div
                      className="h-full rounded-full bg-emerald-500 transition-[width]"
                      style={{ width: `${Math.min(100, Math.max(0, percent))}%` }}
                    />
                  </div>
                </div>
              )}

              {selected && files.length === 0 && !busy && (
                <p className="text-sm text-zinc-500">Esta carpeta no tiene archivos.</p>
              )}
              {selected && files.length > 0 && (
                <ul className="max-h-[50vh] divide-y divide-ink-700 overflow-auto rounded-lg border border-ink-700 bg-ink-800 text-sm">
                  {files.map((file) => (
                    <li key={file.name} className="flex items-center justify-between gap-3 px-3 py-2">
                      <span className="min-w-0 truncate text-zinc-200">{file.name}</span>
                      <span className="shrink-0 text-[11px] text-zinc-500">{formatBytes(file.bytes)}</span>
                    </li>
                  ))}
                </ul>
              )}
              {!selected && (
                <p className="text-sm text-zinc-500">Elegí una carpeta para ver sus archivos.</p>
              )}
            </div>
          </section>
        </div>

        {pendingDelete && (
          <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-4 sm:items-center">
            <div className="w-full max-w-md rounded-xl border border-ink-600 bg-ink-800 p-4 shadow-xl">
              <h2 className="text-sm font-medium text-zinc-100">Borrar vuelo crudo</h2>
              <p className="mt-2 text-sm text-zinc-400">
                Se elimina la carpeta <span className="text-zinc-200">{pendingDelete.name}</span>{" "}
                ({pendingDelete.files} archivos · {formatBytes(pendingDelete.bytes)}). No se tocan
                mosaicos ni proyectos.
              </p>
              {pendingDelete.mosaicos > 0 && (
                <p className="mt-2 text-sm text-amber-200">
                  Hay {pendingDelete.mosaicos} mosaico{pendingDelete.mosaicos === 1 ? "" : "s"} con
                  el mismo nombre: se dejan.
                </p>
              )}
              <label className="mt-4 block text-xs text-zinc-500">
                Escribí el nombre de la carpeta para confirmar
                <input
                  value={confirmName}
                  onChange={(e) => setConfirmName(e.target.value)}
                  autoComplete="off"
                  autoFocus
                  placeholder={pendingDelete.name}
                  className="mt-1 h-9 w-full rounded-md border border-ink-600 bg-ink-900 px-3 text-sm text-zinc-100 outline-none focus:border-zinc-400"
                />
              </label>
              <div className="mt-4 flex justify-end gap-2">
                <button
                  type="button"
                  disabled={deleting}
                  onClick={() => {
                    setPendingDelete(null);
                    setConfirmName("");
                  }}
                  className="h-9 rounded-md px-3 text-sm text-zinc-300 hover:bg-ink-700"
                >
                  Cancelar
                </button>
                <button
                  type="button"
                  disabled={deleting || confirmName !== pendingDelete.name}
                  onClick={confirmDelete}
                  className="h-9 rounded-md bg-red-600 px-3 text-sm font-medium text-white disabled:cursor-not-allowed disabled:opacity-40"
                >
                  {deleting ? "Borrando…" : "Borrar vuelo"}
                </button>
              </div>
            </div>
          </div>
        )}

      </main>
    </div>
  );
}
