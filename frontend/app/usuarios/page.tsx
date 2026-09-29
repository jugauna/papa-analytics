"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { AppHeader } from "@/components/AppHeader";
import { api } from "@/lib/api";
import { parseUtcMs } from "@/lib/time";
import type { AuthUser, LoginEvent, LoginEventPage, UserRole } from "@/lib/types";

function formatWhen(value: string) {
  const ms = parseUtcMs(value);
  if (Number.isNaN(ms)) return value;
  return new Date(ms).toLocaleString("es-AR", {
    timeZone: "America/Argentina/Buenos_Aires",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export default function UsersPage() {
  const router = useRouter();
  const [me, setMe] = useState<AuthUser | null>(null);
  const [tab, setTab] = useState<"usuarios" | "accesos">("usuarios");
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("editor");
  const [error, setError] = useState("");
  const [events, setEvents] = useState<LoginEvent[]>([]);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);

  async function load() {
    try {
      const user = await api.me();
      if (user.role !== "admin") {
        router.replace("/");
        return;
      }
      setMe(user);
      setUsers(await api.listUsers());
    } catch {
      router.replace("/login");
    }
  }

  async function loadAccesos(nextPage = page) {
    const data: LoginEventPage = await api.listAccesos(nextPage);
    setEvents(data.items);
    setPage(data.page);
    setPages(data.pages);
    setTotal(data.total);
  }

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    if (tab !== "usuarios" || !me) return;
    const timer = window.setInterval(() => {
      api.listUsers().then(setUsers).catch(() => {});
    }, 20000);
    return () => window.clearInterval(timer);
  }, [tab, me]);

  useEffect(() => {
    if (tab !== "accesos" || !me) return;
    loadAccesos(1).catch((err) => {
      setError(err instanceof Error ? err.message : "No se pudieron leer los accesos");
    });
  }, [tab, me]);

  async function create(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      await api.createUser(username, password, role);
      setUsername("");
      setPassword("");
      setRole("editor");
      setUsers(await api.listUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear");
    }
  }

  async function toggle(user: AuthUser) {
    if (user.id === me?.id) return;
    await api.updateUser(user.id, { active: !user.active });
    setUsers(await api.listUsers());
  }

  async function changeRole(user: AuthUser, next: UserRole) {
    await api.updateUser(user.id, { role: next });
    setUsers(await api.listUsers());
  }

  if (!me) {
    return <div className="flex h-screen items-center justify-center bg-ink-900 text-sm text-zinc-400">Cargando…</div>;
  }

  return (
    <div className="min-h-dvh bg-ink-900">
      <AppHeader user={me} current="usuarios" />
      <main className="mx-auto max-w-4xl px-4 py-6 sm:px-6 sm:py-8">
        <div className="mb-6 flex gap-1 rounded-lg bg-ink-800 p-1 text-sm">
          <button
            type="button"
            onClick={() => setTab("usuarios")}
            className={`rounded-md px-3 py-1.5 ${tab === "usuarios" ? "bg-ink-700 text-white" : "text-zinc-400"}`}
          >
            Usuarios
          </button>
          <button
            type="button"
            onClick={() => setTab("accesos")}
            className={`rounded-md px-3 py-1.5 ${tab === "accesos" ? "bg-ink-700 text-white" : "text-zinc-400"}`}
          >
            Accesos
          </button>
        </div>

        {error && <p className="mb-4 text-sm text-red-400">{error}</p>}

        {tab === "usuarios" && (
          <>
            <form
              onSubmit={create}
              className="mb-8 grid grid-cols-1 gap-2 rounded-xl border border-ink-700 bg-ink-800 p-4 sm:grid-cols-[1fr_1fr_140px_auto]"
            >
              <input
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Usuario"
                className="h-9 rounded-md border border-ink-600 bg-ink-900 px-3 text-sm"
              />
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Contraseña (8+)"
                className="h-9 rounded-md border border-ink-600 bg-ink-900 px-3 text-sm"
              />
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="h-9 rounded-md border border-ink-600 bg-ink-900 px-2 text-sm"
              >
                <option value="editor">editor</option>
                <option value="visor">visor</option>
                <option value="admin">admin</option>
              </select>
              <button className="h-9 rounded-md bg-white px-4 text-sm font-medium text-ink-900">
                Agregar
              </button>
            </form>
            <div className="space-y-2">
              {users.map((user) => (
                <div
                  key={user.id}
                  className="flex flex-col gap-3 rounded-lg border border-ink-700 bg-ink-800 px-4 py-3 text-sm sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <div className="flex items-center gap-2 font-medium">
                      <span
                        title={user.online ? "En línea" : "Desconectado"}
                        className={`inline-block h-2.5 w-2.5 shrink-0 rounded-full ${
                          user.online ? "bg-emerald-400" : "bg-zinc-600"
                        }`}
                      />
                      {user.username}
                      {!user.active && <span className="text-[11px] font-normal text-zinc-500">inactivo</span>}
                    </div>
                    <div className="text-[11px] text-zinc-500">{user.role}</div>
                  </div>
                  <div className="flex items-center gap-2">
                    <select
                      value={user.role}
                      disabled={user.id === me.id}
                      onChange={(e) => changeRole(user, e.target.value as UserRole)}
                      className="h-8 rounded-md border border-ink-600 bg-ink-900 px-2 text-xs"
                    >
                      <option value="admin">admin</option>
                      <option value="editor">editor</option>
                      <option value="visor">visor</option>
                    </select>
                    <button
                      disabled={user.id === me.id}
                      onClick={() => toggle(user)}
                      className="h-8 rounded-md border border-ink-600 px-2 text-xs disabled:opacity-40"
                    >
                      {user.active ? "Desactivar" : "Activar"}
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </>
        )}

        {tab === "accesos" && (
          <div>
            <p className="mb-3 text-xs text-zinc-500">
              Intentos de ingreso, los más recientes primero. {total} registro{total === 1 ? "" : "s"}.
            </p>
            <div className="overflow-x-auto rounded-lg border border-ink-700">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="bg-ink-800 text-[11px] uppercase tracking-wide text-zinc-500">
                  <tr>
                    <th className="px-3 py-2 font-medium">Fecha</th>
                    <th className="px-3 py-2 font-medium">Usuario</th>
                    <th className="px-3 py-2 font-medium">Resultado</th>
                    <th className="px-3 py-2 font-medium">Motivo</th>
                    <th className="px-3 py-2 font-medium">IP</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ink-700 bg-ink-850">
                  {events.length === 0 && (
                    <tr>
                      <td colSpan={5} className="px-3 py-6 text-center text-zinc-500">
                        Todavía no hay ingresos registrados.
                      </td>
                    </tr>
                  )}
                  {events.map((event) => (
                    <tr key={event.id}>
                      <td className="whitespace-nowrap px-3 py-2 text-zinc-300">{formatWhen(event.created_at)}</td>
                      <td className="px-3 py-2">{event.username || "—"}</td>
                      <td className="px-3 py-2">
                        <span className={event.ok ? "text-emerald-300" : "text-red-300"}>
                          {event.ok ? "OK" : "Fallo"}
                        </span>
                      </td>
                      <td className="px-3 py-2 text-zinc-500">{event.ok ? "—" : event.reason || "—"}</td>
                      <td className="px-3 py-2 font-mono text-[11px] text-zinc-400">{event.ip || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {pages > 1 && (
              <div className="mt-3 flex items-center justify-between text-xs text-zinc-500">
                <span>
                  Página {page} de {pages}
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={page <= 1}
                    onClick={() => loadAccesos(page - 1)}
                    className="rounded-md border border-ink-600 px-2 py-1 disabled:opacity-40"
                  >
                    Anterior
                  </button>
                  <button
                    type="button"
                    disabled={page >= pages}
                    onClick={() => loadAccesos(page + 1)}
                    className="rounded-md border border-ink-600 px-2 py-1 disabled:opacity-40"
                  >
                    Siguiente
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}
