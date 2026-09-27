"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { SessionBar } from "@/components/SessionBar";
import { api } from "@/lib/api";
import type { AuthUser, DepositoFlight } from "@/lib/types";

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
  const [name, setName] = useState(todaySlug());
  const [selected, setSelected] = useState("");
  const [busy, setBusy] = useState("");
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");

  const canEdit = user?.role === "admin" || user?.role === "editor";

  async function load() {
    try {
      const me = await api.me();
      setUser(me);
      setFlights(await api.listDeposito());
    } catch {
      router.replace("/login");
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const slug = name.trim().replace(/\s+/g, "-");
      const flight = await api.createDepositoFlight(slug);
      setSelected(flight.name);
      setName(todaySlug());
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear el vuelo");
    }
  }

  async function upload(list: FileList | null) {
    if (!list?.length) return;
    const target = selected || (await ensureFlight());
    if (!target) return;
    const files = Array.from(list);
    setBusy(target);
    setError("");
    let done = 0;
    let skipped = 0;
    try {
      for (const file of files) {
        setProgress(`${done + 1}/${files.length} ${file.name}`);
        const result = await api.uploadDepositoFile(target, file);
        if (result.skipped) skipped += 1;
        done += 1;
      }
      setProgress(`Listo: ${done} archivos${skipped ? `, ${skipped} ya estaban` : ""}`);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Falló la subida");
    } finally {
      setBusy("");
    }
  }

  async function ensureFlight() {
    const slug = (name.trim() || todaySlug()).replace(/\s+/g, "-");
    try {
      const flight = await api.createDepositoFlight(slug);
      setSelected(flight.name);
      return flight.name;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Creá un vuelo primero");
      return "";
    }
  }

  return (
    <div className="min-h-dvh bg-ink-900">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-700 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <Link href="/" className="text-zinc-400 hover:text-white">
            ← Proyectos
          </Link>
          <div className="text-sm font-medium">Depósito</div>
        </div>
        {user && <SessionBar user={user} />}
      </header>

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
          <label className="mb-6 block cursor-pointer rounded-xl border border-dashed border-ink-600 bg-ink-800 px-4 py-8 text-center text-sm text-zinc-300">
            {busy ? progress : selected ? `Subir fotos a ${selected}` : "Subir fotos (crea el vuelo si hace falta)"}
            <input
              type="file"
              multiple
              className="hidden"
              disabled={Boolean(busy)}
              onChange={(e) => {
                upload(e.target.files);
                e.target.value = "";
              }}
            />
          </label>
        )}

        {error && <p className="mb-4 text-sm text-red-300">{error}</p>}
        {!busy && progress && <p className="mb-4 text-sm text-zinc-400">{progress}</p>}

        <div className="space-y-2">
          {flights.length === 0 && (
            <p className="text-sm text-zinc-500">Todavía no hay vuelos en el Depósito.</p>
          )}
          {flights.map((flight) => (
            <button
              key={flight.name}
              type="button"
              onClick={() => setSelected(flight.name)}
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
      </main>
    </div>
  );
}
