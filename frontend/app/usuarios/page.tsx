"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { SessionBar } from "@/components/SessionBar";
import { api } from "@/lib/api";
import type { AuthUser, UserRole } from "@/lib/types";

export default function UsersPage() {
  const router = useRouter();
  const [me, setMe] = useState<AuthUser | null>(null);
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("editor");
  const [error, setError] = useState("");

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

  useEffect(() => {
    load();
  }, []);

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
    <div className="min-h-screen bg-ink-900">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-ink-700 px-4 py-3 sm:px-6">
        <div className="flex items-center gap-3">
          <Link href="/" className="text-zinc-400 hover:text-white">
            ← Proyectos
          </Link>
          <div className="text-sm font-medium">Usuarios</div>
        </div>
        <SessionBar user={me} />
      </header>
      <main className="mx-auto max-w-3xl px-4 py-6 sm:px-6 sm:py-8">
        <form onSubmit={create} className="mb-8 grid grid-cols-1 gap-2 rounded-xl border border-ink-700 bg-ink-800 p-4 sm:grid-cols-[1fr_1fr_140px_auto]">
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
        {error && <p className="mb-4 text-sm text-red-400">{error}</p>}
        <div className="space-y-2">
          {users.map((user) => (
            <div
              key={user.id}
              className="flex flex-col gap-3 rounded-lg border border-ink-700 bg-ink-800 px-4 py-3 text-sm sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <div className="font-medium">
                  {user.username}
                  {!user.active && <span className="ml-2 text-[11px] text-zinc-500">inactivo</span>}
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
      </main>
    </div>
  );
}
