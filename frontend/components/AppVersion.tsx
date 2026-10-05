"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { AppVersion as Version } from "@/lib/types";

let cached: Promise<Version | null> | null = null;

function loadVersion() {
  cached ??= api.version().catch(() => null);
  return cached;
}

// "v1.0.0 · c7f9b52"; el commit se esconde en pantallas chicas salvo con withCommit.
export function AppVersion({ className = "", withCommit = false }: { className?: string; withCommit?: boolean }) {
  const [version, setVersion] = useState<Version | null>(null);

  useEffect(() => {
    let alive = true;
    loadVersion().then((value) => alive && setVersion(value));
    return () => {
      alive = false;
    };
  }, []);

  if (!version) return null;
  return (
    <span
      className={`whitespace-nowrap tabular-nums ${className}`}
      title={version.built ? `Armada el ${version.built} (UTC)` : "Sin fecha de armado"}
    >
      v{version.version}
      {version.commit && (
        <span className={withCommit ? "" : "hidden sm:inline"}> · {version.commit}</span>
      )}
    </span>
  );
}
