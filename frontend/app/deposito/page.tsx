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

  const canEdit = user?.role === "admin" || user?.role === "editor";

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

      <main className="mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-8">
        <p className="mb-6 text-sm text-zinc-500">
          Creá un vuelo con fecha y lote, después subí las fotos sueltas (no un ZIP). Cada JPEG
          entra por HTTPS. Si se corta, al repetir saltea las que ya están.
        </p>

        {canEdit && (
          <form onSubmit={create} className="mb-6 flex flex-col gap-2 sm:flex-row">
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="2026-09-18_2-ruta"
              className="h-9 min-w-0 flex-1 rounded-md border border-ink-600 bg-ink-800 px-3 text-sm outline-none focus:border-zinc-400"
            />
            <button className="h-9 rounded-md bg-white px-4 text-sm font-medium text-ink-900">
              Nuevo vuelo
            </button>
          </form>
        )}

        {canEdit && (
          <label className="mb-3 block cursor-pointer rounded-xl border border-dashed border-ink-600 bg-ink-800 px-4 py-8 text-center text-sm text-zinc-300">
            {busy
              ? `Subiendo ${currentName || "archivo"}…`
              : selected
                ? `Elegí fotos para ${selected}`
                : "Elegí fotos (crea el vuelo si hace falta)"}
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

        {error && <p className="mb-4 text-sm text-red-300">{error}</p>}
        {doneMessage && !busy && (
          <p className="mb-4 rounded-md border border-emerald-800 bg-emerald-950/50 px-3 py-2 text-sm text-emerald-200">
            {doneMessage}
          </p>
        )}

        <div className="space-y-2">
          {flights.length === 0 && (
            <p className="text-sm text-zinc-500">Todavía no hay vuelos en el Depósito.</p>
          )}
          {flights.map((flight) => (
            <button
              key={flight.name}
              type="button"
              onClick={() => selectFlight(flight.name)}
              className={`flex w-full items-center justify-between rounded-lg border px-4 py-3 text-left text-sm ${
                selected === flight.name
                  ? "border-zinc-400 bg-ink-800"
                  : "border-ink-700 bg-ink-800/60 hover:border-ink-500"
              }`}
            >
              <div>
                <div className="font-medium">{flight.name}</div>
                <div className="text-[11px] text-zinc-500">
                  {flight.images} fotos · {flight.files} archivos · {formatBytes(flight.bytes)}
                  {flight.mosaicos ? ` · ${flight.mosaicos} mosaicos` : ""}
                </div>
              </div>
              {selected === flight.name && <span className="text-[11px] text-zinc-400">elegido</span>}
            </button>
          ))}
        </div>

        {selected && files.length > 0 && (
          <div className="mt-6">
            <h2 className="mb-2 text-xs font-medium uppercase tracking-wide text-zinc-500">
              Archivos en {selected}
            </h2>
            <ul className="divide-y divide-ink-700 rounded-lg border border-ink-700 bg-ink-800 text-sm">
              {files.map((file) => (
                <li key={file.name} className="flex items-center justify-between px-3 py-2">
                  <span className="min-w-0 truncate text-zinc-200">{file.name}</span>
                  <span className="shrink-0 text-[11px] text-zinc-500">{formatBytes(file.bytes)}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </main>
    </div>
  );
}
