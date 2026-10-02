"use client";

import { useState } from "react";

import type { CultivoFlight } from "@/lib/types";

const W = 260;
const H = 84;
const PAD = { top: 10, right: 34, bottom: 16, left: 30 };
const LINE = "#38bdf8";
const SURFACE = "#111113";

type Point = { id: string; name: string; time: number; value: number };

function shortDate(time: number) {
  return new Date(time).toLocaleDateString("es-AR", { day: "2-digit", month: "2-digit" });
}

/** Una medida del lote a lo largo de la campaña. Una sola escala por gráfico. */
export function LotCurve({
  title,
  flights,
  currentId,
  value,
  format,
  domain,
}: {
  title: string;
  flights: CultivoFlight[];
  currentId: string;
  value: (flight: CultivoFlight) => number | null | undefined;
  format: (value: number) => string;
  domain?: [number, number];
}) {
  const [hover, setHover] = useState<Point | null>(null);
  const points: Point[] = flights
    .filter((flight) => flight.flight_started_at && value(flight) != null)
    .map((flight) => ({
      id: flight.id,
      name: flight.name,
      time: new Date(flight.flight_started_at as string).getTime(),
      value: value(flight) as number,
    }))
    .sort((a, b) => a.time - b.time);
  if (points.length < 2) return null;

  const values = points.map((p) => p.value);
  let [lo, hi] = domain ?? [Math.min(...values), Math.max(...values)];
  if (!domain) {
    const span = Math.max(hi - lo, 0.02);
    lo -= span * 0.15;
    hi += span * 0.15;
  }
  const t0 = points[0].time;
  const t1 = points[points.length - 1].time;
  const x = (time: number) =>
    PAD.left + ((time - t0) / Math.max(t1 - t0, 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => PAD.top + (1 - (v - lo) / (hi - lo)) * (H - PAD.top - PAD.bottom);
  const path = points.map((p, i) => `${i ? "L" : "M"}${x(p.time).toFixed(1)},${y(p.value).toFixed(1)}`).join("");
  const last = points[points.length - 1];
  const current = points.find((p) => p.id === currentId);
  const shown = hover ?? current ?? last;

  return (
    <figure className="mt-3">
      <figcaption className="flex items-baseline justify-between text-[11px]">
        <span className="text-zinc-300">{title}</span>
        <span className="text-zinc-400">
          {shortDate(shown.time)} · {format(shown.value)}
          {hover && hover.id !== currentId ? ` · ${hover.name}` : ""}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="mt-1 w-full"
        role="img"
        aria-label={`${title}: ${points.map((p) => `${shortDate(p.time)} ${format(p.value)}`).join(", ")}`}
        onMouseLeave={() => setHover(null)}
      >
        {[lo, hi].map((v) => (
          <g key={v}>
            <line x1={PAD.left} x2={W - PAD.right} y1={y(v)} y2={y(v)} stroke="#27272a" strokeWidth={1} />
            <text x={PAD.left - 4} y={y(v) + 3} textAnchor="end" fontSize={9} fill="#71717a">
              {format(v)}
            </text>
          </g>
        ))}
        <text x={PAD.left} y={H - 3} fontSize={9} fill="#71717a">
          {shortDate(t0)}
        </text>
        <text x={W - PAD.right} y={H - 3} fontSize={9} fill="#71717a" textAnchor="end">
          {shortDate(t1)}
        </text>
        {hover && (
          <line
            x1={x(hover.time)}
            x2={x(hover.time)}
            y1={PAD.top}
            y2={H - PAD.bottom}
            stroke="#52525b"
            strokeWidth={1}
          />
        )}
        <path d={path} fill="none" stroke={LINE} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {points.map((p) => (
          <circle
            key={p.id}
            cx={x(p.time)}
            cy={y(p.value)}
            r={p.id === currentId || p.id === hover?.id ? 5 : 4}
            fill={p.id === currentId ? "#ffffff" : LINE}
            stroke={SURFACE}
            strokeWidth={2}
          />
        ))}
        <text x={x(last.time) + 8} y={y(last.value) + 3} fontSize={9} fill="#d4d4d8">
          {format(last.value)}
        </text>
        {points.map((p) => (
          <circle
            key={`hit-${p.id}`}
            cx={x(p.time)}
            cy={y(p.value)}
            r={12}
            fill="transparent"
            onMouseEnter={() => setHover(p)}
          />
        ))}
      </svg>
    </figure>
  );
}
