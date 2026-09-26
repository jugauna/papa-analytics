export function formatElapsed(seconds: number): string {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const secs = total % 60;
  if (hours > 0) {
    return `${hours} h ${String(minutes).padStart(2, "0")} min ${String(secs).padStart(2, "0")} s`;
  }
  if (minutes > 0) {
    return `${minutes} min ${String(secs).padStart(2, "0")} s`;
  }
  return `${secs} s`;
}

/** SQLite/FastAPI often emit UTC without Z; Date.parse would treat that as local. */
export function parseUtcMs(iso?: string | null): number {
  if (!iso) return Number.NaN;
  const trimmed = iso.trim();
  if (!trimmed) return Number.NaN;
  const normalized = /Z$|[+-]\d{2}:?\d{2}$/.test(trimmed) ? trimmed : `${trimmed}Z`;
  return Date.parse(normalized);
}

export function jobElapsedSeconds(
  job: {
    status: string;
    started_at?: string | null;
    created_at: string;
    finished_at?: string | null;
    elapsed_seconds?: number;
  },
  nowMs = Date.now(),
): number {
  const fromApi = typeof job.elapsed_seconds === "number" ? job.elapsed_seconds : null;
  if (["completed", "failed", "canceled"].includes(job.status) && fromApi != null) {
    return fromApi;
  }

  const start = parseUtcMs(job.started_at || job.created_at);
  if (!Number.isNaN(start)) {
    const end = ["completed", "failed", "canceled"].includes(job.status)
      ? parseUtcMs(job.finished_at) || nowMs
      : nowMs;
    return Math.max(0, (end - start) / 1000);
  }

  return fromApi ?? 0;
}
