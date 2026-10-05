"use client";

import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";
import { AppVersion } from "@/components/AppVersion";
import type { AuthUser } from "@/lib/types";

type NavId = "proyectos" | "deposito" | "usuarios" | "visor";

const ROLE_LABEL: Record<string, string> = {
  admin: "Administrador",
  editor: "Editor",
  visor: "Visor",
};

function initials(username: string) {
  const parts = username.trim().split(/[._\s-]+/).filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return username.slice(0, 2).toUpperCase();
}

export function AppHeader({
  user,
  current,
  left,
}: {
  user: AuthUser;
  current: NavId;
  left?: ReactNode;
}) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (!menuRef.current?.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  async function logout() {
    await api.logout();
    router.replace("/login");
  }

  const links: { id: NavId; href: string; label: string; show: boolean }[] = [
    { id: "proyectos", href: "/", label: "Proyectos", show: true },
    { id: "deposito", href: "/deposito", label: "Depósito", show: true },
    { id: "usuarios", href: "/usuarios", label: "Usuarios", show: user.role === "admin" },
  ];

  return (
    <header className="grid shrink-0 grid-cols-[1fr_auto_1fr] items-center gap-2 border-b border-ink-700 px-3 py-2 sm:px-6">
      <div className="flex min-w-0 items-center gap-2">
        {left ?? (
          <Link href="/" className="flex min-w-0 items-center gap-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-emerald-600 text-sm font-semibold">
              P
            </div>
            <span className="hidden truncate text-sm font-medium sm:inline">Papa Analytics</span>
          </Link>
        )}
      </div>
      <nav className="flex items-center gap-1 rounded-lg bg-ink-800 p-1 text-xs sm:text-sm">
        {links
          .filter((item) => item.show)
          .map((item) => (
            <Link
              key={item.id}
              href={item.href}
              className={`rounded-md px-2.5 py-1.5 sm:px-3 ${
                current === item.id ? "bg-ink-700 text-white" : "text-zinc-400 hover:text-zinc-200"
              }`}
            >
              {item.label}
            </Link>
          ))}
      </nav>
      <div className="flex items-center justify-end gap-2" ref={menuRef}>
        <AppVersion className="text-[11px] text-zinc-500" />
        <div className="relative">
          <button
            type="button"
            onClick={() => setOpen((value) => !value)}
            className="flex h-8 w-8 items-center justify-center rounded-full bg-ink-700 text-[11px] font-medium text-zinc-200 hover:bg-ink-600"
            aria-expanded={open}
            aria-haspopup="dialog"
          >
            {initials(user.username)}
          </button>
          {open && (
            <div className="absolute right-0 top-10 z-50 w-56 rounded-xl border border-ink-600 bg-ink-800 p-3 shadow-xl">
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded-full bg-ink-700 text-sm font-medium text-zinc-100">
                  {initials(user.username)}
                </div>
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-zinc-100">{user.username}</div>
                  <div className="text-[11px] text-zinc-400">{ROLE_LABEL[user.role] || user.role}</div>
                </div>
              </div>
              <div className="mt-3 border-t border-ink-600 pt-2 text-[11px] text-zinc-500">
                Papa Analytics <AppVersion withCommit />
              </div>
            </div>
          )}
        </div>
        <button type="button" onClick={logout} className="text-xs text-zinc-400 hover:text-white">
          Salir
        </button>
      </div>
    </header>
  );
}
