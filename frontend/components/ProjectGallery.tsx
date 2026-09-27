"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AppHeader } from "@/components/AppHeader";
import { api } from "@/lib/api";
import type { AuthUser, Project } from "@/lib/types";

export function ProjectGallery() {
  const router = useRouter();
  const [projects, setProjects] = useState<Project[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const [backendOk, setBackendOk] = useState<boolean | null>(null);
  const [user, setUser] = useState<AuthUser | null>(null);
  const [pendingDelete, setPendingDelete] = useState<Project | null>(null);
  const [confirmName, setConfirmName] = useState("");
  const [deleting, setDeleting] = useState(false);

  async function load() {
    try {
      await api.health();
      setBackendOk(true);
      const me = await api.me();
      setUser(me);
      setProjects(await api.listProjects());
    } catch (err) {
      const message = err instanceof Error ? err.message : "";
      if (message.toLowerCase().includes("sesión") || message.toLowerCase().includes("iniciá")) {
        router.replace("/login");
        return;
      }
      setBackendOk(false);
      setError("No se pudo conectar. ¿Está Docker en marcha?");
    }
  }

  useEffect(() => {
    load();
  }, []);

  const canEdit = user?.role === "admin" || user?.role === "editor";

  async function create() {
    const project = await api.createProject(name.trim() || "Proyecto sin nombre");
    router.push(`/projects/${project.id}`);
  }

  function openDelete(project: Project) {
    setError("");
    setConfirmName("");
    setPendingDelete(project);
  }

  async function confirmDelete() {
    if (!pendingDelete || confirmName !== pendingDelete.name) return;
    setDeleting(true);
    setError("");
    try {
      await api.deleteProject(pendingDelete.id);
      setProjects((list) => list.filter((item) => item.id !== pendingDelete.id));
      setPendingDelete(null);
      setConfirmName("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo eliminar");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <div className="min-h-dvh bg-ink-900">
      {user && <AppHeader user={user} current="proyectos" />}
      {!user && (
        <div className="border-b border-ink-700 px-4 py-3 text-[11px] text-zinc-500">
          {backendOk === null ? "Conectando…" : backendOk ? "En línea" : "Offline"}
        </div>
      )}

      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6 sm:py-8">
        <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-xl font-medium">Todos los proyectos</h1>
            <p className="mt-1 text-sm text-zinc-500">
              Importá un GeoTIFF, o subí el vuelo en{" "}
              <Link href="/deposito" className="text-zinc-300 underline">
                Depósito
              </Link>
              .
            </p>
          </div>
          {canEdit && (
            <div className="flex w-full gap-2 sm:w-auto">
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="Nombre del proyecto"
                className="h-9 min-w-0 flex-1 rounded-md border border-ink-600 bg-ink-800 px-3 text-sm outline-none focus:border-zinc-400 sm:w-56 sm:flex-none"
              />
              <button
                onClick={create}
                className="h-9 rounded-md bg-white px-4 text-sm font-medium text-ink-900"
              >
                Nuevo proyecto
              </button>
            </div>
          )}
        </div>

        {error && <p className="mb-4 text-sm text-red-400">{error}</p>}

        {pendingDelete && (
          <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-4 sm:items-center">
            <div className="w-full max-w-md rounded-xl border border-ink-600 bg-ink-800 p-4 shadow-xl">
              <h2 className="text-sm font-medium text-zinc-100">Borrar proyecto</h2>
              <p className="mt-2 text-sm text-zinc-400">
                Se elimina <span className="text-zinc-200">{pendingDelete.name}</span> y sus capas
                del servidor. El crudo del Depósito no se toca.
              </p>
              <label className="mt-4 block text-xs text-zinc-500">
                Escribí el nombre del proyecto para confirmar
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
                  {deleting ? "Borrando…" : "Borrar proyecto"}
                </button>
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((project) => (
            <div
              key={project.id}
              className="relative rounded-xl border border-ink-700 bg-ink-800 transition hover:border-zinc-500"
            >
              <a href={`/projects/${project.id}`} className="block p-4 text-left">
                <div className="mb-4 flex h-16 w-16 items-center justify-center rounded-lg bg-ink-700">
                  <CubeIcon />
                </div>
                <div className="pr-16 text-sm font-medium">{project.name}</div>
                <div className="mt-1 text-[11px] text-zinc-500">
                  {project.has_orthomosaic
                    ? `${project.layer_count} capas · ${project.zone_count} zonas`
                    : "A este proyecto le faltan datos"}
                </div>
              </a>
              {canEdit && (
                <button
                  type="button"
                  onClick={() => openDelete(project)}
                  className="absolute right-3 top-3 rounded-md border border-ink-600 px-2 py-1 text-[11px] text-zinc-400 hover:border-red-400 hover:text-red-200"
                >
                  Eliminar
                </button>
              )}
            </div>
          ))}
          {canEdit && (
            <button
              onClick={create}
              className="flex min-h-[160px] items-center justify-center rounded-xl border border-dashed border-ink-600 text-sm text-zinc-400 hover:border-zinc-400"
            >
              + Nuevo proyecto
            </button>
          )}
        </div>
      </main>
    </div>
  );
}

function CubeIcon() {
  return (
    <svg width="36" height="36" viewBox="0 0 36 36" fill="none">
      <path d="M18 4l12 7v14L18 32 6 25V11l12-7z" stroke="#e4e4e7" strokeWidth="1.6" />
      <path d="M18 18l12-7M18 18v14M18 18L6 11" stroke="#e4e4e7" strokeWidth="1.6" />
      <path d="M22 10l8 12-10 4" fill="#22c55e" opacity="0.9" />
    </svg>
  );
}
