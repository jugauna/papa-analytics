"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { AppVersion } from "@/components/AppVersion";

export default function LoginPage() {
  const router = useRouter();
  const [setup, setSetup] = useState(false);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api
      .me()
      .then(() => router.replace("/"))
      .catch(() => {
        api
          .authStatus()
          .then((s) => setSetup(s.needs_setup))
          .catch(() => undefined);
      });
  }, [router]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (setup) await api.setup(username, password);
      else await api.login(username, password);
      router.replace("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo entrar");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-dvh items-center justify-center bg-ink-900 px-4">
      <form
        onSubmit={submit}
        className="w-full max-w-sm rounded-xl border border-ink-700 bg-ink-800 p-6"
      >
        <div className="mb-5 flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-emerald-600 text-sm font-semibold">
            P
          </div>
          <div>
            <div className="text-sm font-medium">Papa Analytics</div>
            <div className="text-[11px] text-zinc-500">
              {setup ? "Creá el administrador" : "Iniciar sesión"}
            </div>
          </div>
        </div>
        {setup && (
          <p className="mb-4 text-xs text-zinc-400">
            Primera vez: este usuario será admin. Contraseña de 8 caracteres o más.
          </p>
        )}
        <label className="mb-3 block text-xs text-zinc-400">
          Usuario
          <input
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            autoComplete="username"
            className="mt-1 h-9 w-full rounded-md border border-ink-600 bg-ink-900 px-3 text-sm text-white outline-none focus:border-zinc-400"
          />
        </label>
        <label className="mb-4 block text-xs text-zinc-400">
          Contraseña
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={setup ? "new-password" : "current-password"}
            className="mt-1 h-9 w-full rounded-md border border-ink-600 bg-ink-900 px-3 text-sm text-white outline-none focus:border-zinc-400"
          />
        </label>
        {error && <p className="mb-3 text-xs text-red-400">{error}</p>}
        <button
          type="submit"
          disabled={busy}
          className="h-9 w-full rounded-md bg-white text-sm font-medium text-ink-900 disabled:opacity-50"
        >
          {busy ? "Entrando…" : setup ? "Crear administrador" : "Entrar"}
        </button>
        <p className="mt-4 text-center text-[11px] text-zinc-600">
          Papa Analytics <AppVersion withCommit />
        </p>
      </form>
    </div>
  );
}
