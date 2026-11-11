"use client";

import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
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
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const [navOpen, setNavOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLElement>(null);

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

  // Menú hamburguesa (celular): se cierra al cambiar de página, con Escape o tocando afuera.
  useEffect(() => setNavOpen(false), [pathname]);
  useEffect(() => {
    if (!navOpen) return;
    function onPointer(event: MouseEvent | TouchEvent) {
      if (!headerRef.current?.contains(event.target as Node)) setNavOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setNavOpen(false);
    }
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("touchstart", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("touchstart", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [navOpen]);

  async function logout() {
    await api.logout();
    router.replace("/login");
  }

  const links: { id: NavId; href: string; label: string; show: boolean }[] = [
    { id: "proyectos", href: "/", label: "Proyectos", show: true },
    { id: "deposito", href: "/deposito", label: "Depósito", show: true },
    { id: "usuarios", href: "/usuarios", label: "Usuarios", show: user.role === "admin" },
  ];
  const visibleLinks = links.filter((item) => item.show);

  return (
    <header
      ref={headerRef}
      className="relative z-50 grid shrink-0 grid-cols-[1fr_auto] items-center gap-2 border-b border-ink-700 px-3 py-2 sm:grid-cols-[1fr_auto_1fr] sm:px-6"
    >
      <div className="flex min-w-0 items-center gap-2">
        <button
          type="button"
          onClick={() => setNavOpen((value) => !value)}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md text-zinc-300 hover:bg-ink-700 sm:hidden"
          aria-label={navOpen ? "Cerrar menú" : "Abrir menú"}
          aria-expanded={navOpen}
          aria-controls="menu-movil"
        >
          <svg
            width="20"
            height="20"
            viewBox="0 0 20 20"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
          >
            {navOpen ? <path d="M4 4l12 12M16 4L4 16" /> : <path d="M3 5h14M3 10h14M3 15h14" />}
          </svg>
        </button>
        {left ?? (
          <Link href="/" className="flex min-w-0 items-center gap-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-emerald-600 text-sm font-semibold">
              P
            </div>
            <span className="hidden truncate text-sm font-medium sm:inline">Papa Analytics</span>
          </Link>
        )}
      </div>
      <nav className="hidden items-center gap-1 rounded-lg bg-ink-800 p-1 text-sm sm:flex">
        {visibleLinks.map((item) => (
          <Link
            key={item.id}
            href={item.href}
            className={`rounded-md px-3 py-1.5 ${
              current === item.id ? "bg-ink-700 text-white" : "text-zinc-400 hover:text-zinc-200"
            }`}
          >
            {item.label}
          </Link>
        ))}
      </nav>
      <div className="flex items-center justify-end gap-2" ref={menuRef}>
        <AppVersion className="hidden text-[11px] text-zinc-500 sm:inline" />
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
        <button type="button" onClick={logout} className="hidden text-xs text-zinc-400 hover:text-white sm:block">
          Salir
        </button>
      </div>

      {navOpen && (
        <div
          id="menu-movil"
          className="absolute inset-x-0 top-full border-b border-ink-700 bg-ink-850 px-3 pb-3 pt-2 shadow-xl sm:hidden"
        >
          <nav className="flex flex-col gap-1">
            {visibleLinks.map((item) => (
              <Link
                key={item.id}
                href={item.href}
                onClick={() => setNavOpen(false)}
                aria-current={current === item.id ? "page" : undefined}
                className={`rounded-md px-3 py-3 text-sm ${
                  current === item.id ? "bg-ink-700 text-white" : "text-zinc-300 hover:bg-ink-800"
                }`}
              >
                {item.label}
              </Link>
            ))}
          </nav>
          <div className="mt-2 flex items-center justify-between gap-3 border-t border-ink-700 px-3 pt-3">
            <div className="min-w-0">
              <div className="truncate text-sm font-medium text-zinc-100">{user.username}</div>
              <div className="text-[11px] text-zinc-400">
                {ROLE_LABEL[user.role] || user.role} · <AppVersion withCommit />
              </div>
            </div>
            <button
              type="button"
              onClick={logout}
              className="shrink-0 rounded-md border border-ink-600 px-3 py-2 text-sm text-zinc-200 hover:border-zinc-400"
            >
              Salir
            </button>
          </div>
        </div>
      )}
    </header>
  );
}
