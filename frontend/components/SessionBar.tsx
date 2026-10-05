"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { AppVersion, AuthUser } from "@/lib/types";

const ROLE_LABEL: Record<string, string> = {
  admin: "admin",
  editor: "editor",
  visor: "visor",
};

export function SessionBar({ user }: { user: AuthUser }) {
  const router = useRouter();
  const [version, setVersion] = useState<AppVersion | null>(null);

  useEffect(() => {
    api.version().then(setVersion).catch(() => setVersion(null));
  }, []);

  async function logout() {
    await api.logout();
    router.replace("/login");
  }

  return (
    <div className="flex items-center gap-2 text-[11px] text-zinc-400 sm:gap-3">
      {version && (
        <span
          className="hidden text-zinc-600 md:inline"
          title={version.built ? `Armada el ${version.built}` : "Sin fecha de armado"}
        >
          v{version.version}
          {version.commit && ` · ${version.commit}`}
        </span>
      )}
      <span className="hidden sm:inline">
        {user.username}
        <span className="text-zinc-600"> · {ROLE_LABEL[user.role] || user.role}</span>
      </span>
      <Link href="/deposito" className="hover:text-zinc-200">
        Depósito
      </Link>
      {user.role === "admin" && (
        <Link href="/usuarios" className="hidden hover:text-zinc-200 sm:inline">
          Usuarios
        </Link>
      )}
      <button onClick={logout} className="hover:text-zinc-200">
        Salir
      </button>
    </div>
  );
}
