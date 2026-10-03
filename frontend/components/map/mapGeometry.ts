import type maplibregl from "maplibre-gl";
import { geodesicAreaM2, geodesicDistanceM } from "@/lib/geo";
import type { SamplePoint, Zone } from "@/lib/types";
import { fmtHectares, fmtMeters, type HudEdge, type HudModel } from "./DrawHud";

export const emptyHud: HudModel = {
  show: false,
  area: null,
  edges: [],
  canConfirm: false,
  ruler: true,
};

export function emptyFc(): GeoJSON.FeatureCollection {
  return { type: "FeatureCollection", features: [] };
}

export function ringToPolygon(ring: [number, number][]): GeoJSON.Polygon {
  return { type: "Polygon", coordinates: [ring] };
}

export function rectPolygon(a: [number, number], b: [number, number]): GeoJSON.Polygon {
  const [x1, y1] = a;
  const [x2, y2] = b;
  return {
    type: "Polygon",
    coordinates: [
      [
        [x1, y1],
        [x2, y1],
        [x2, y2],
        [x1, y2],
        [x1, y1],
      ],
    ],
  };
}

export function setPointSource(map: maplibregl.Map, id: string, pts: [number, number][]) {
  const src = map.getSource(id) as maplibregl.GeoJSONSource | undefined;
  if (!src) return;
  src.setData({
    type: "FeatureCollection",
    features: pts.map((coordinates, index) => ({
      type: "Feature",
      properties: { index },
      geometry: { type: "Point", coordinates },
    })),
  });
}

export function setMidSource(map: maplibregl.Map, id: string, mids: { pt: [number, number]; index: number }[]) {
  const src = map.getSource(id) as maplibregl.GeoJSONSource | undefined;
  if (!src) return;
  src.setData({
    type: "FeatureCollection",
    features: mids.map((item) => ({
      type: "Feature",
      properties: { index: item.index },
      geometry: { type: "Point", coordinates: item.pt },
    })),
  });
}

export function hit(map: maplibregl.Map, point: maplibregl.Point, layer: string): number | null {
  if (!map.getLayer(layer)) return null;
  const feats = map.queryRenderedFeatures(point, { layers: [layer] });
  const idx = feats[0]?.properties?.index;
  return idx == null ? null : Number(idx);
}

export function hitNear(map: maplibregl.Map, point: maplibregl.Point, layer: string, pad: number): number | null {
  if (!map.getLayer(layer)) return null;
  const feats = map.queryRenderedFeatures(
    [
      [point.x - pad, point.y - pad],
      [point.x + pad, point.y + pad],
    ],
    { layers: [layer] },
  );
  const idx = feats[0]?.properties?.index;
  return idx == null ? null : Number(idx);
}

export function buildHud(
  map: maplibregl.Map,
  ring: [number, number][],
  show: boolean,
  ruler: boolean,
  cursor: [number, number] | null,
): HudModel {
  if (!show || !ring.length) return { ...emptyHud, ruler };
  const first = ring[0];
  const areaPt = map.project({ lng: first[0], lat: first[1] });
  const edges: HudEdge[] = [];
  const n = ring.length;
  const closed = !cursor && n >= 3;
  if (n <= 12) {
    const count = closed ? n : n - 1;
    for (let i = 0; i < count; i += 1) {
      const a = ring[i];
      const b = ring[(i + 1) % n];
      const mid = map.project({ lng: (a[0] + b[0]) / 2, lat: (a[1] + b[1]) / 2 });
      edges.push({ x: mid.x, y: mid.y, label: fmtMeters(geodesicDistanceM(a, b)) });
    }
    if (cursor) {
      const last = ring[n - 1];
      const mid = map.project({ lng: (last[0] + cursor[0]) / 2, lat: (last[1] + cursor[1]) / 2 });
      edges.push({ x: mid.x, y: mid.y, label: fmtMeters(geodesicDistanceM(last, cursor)) });
    }
  }
  const live = cursor && n >= 2 ? [...ring, cursor] : ring;
  const areaM2 = live.length >= 3 ? geodesicAreaM2([...live, live[0]]) : 0;
  return {
    show: true,
    area: live.length >= 3 ? { x: areaPt.x, y: areaPt.y, text: fmtHectares(areaM2) } : null,
    edges,
    canConfirm: n >= 3,
    ruler,
  };
}

export function zonesFc(zones: Zone[], selectedId: string | null): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: zones.map((zone) => ({
      type: "Feature",
      properties: {
        id: zone.id,
        role: zone.role || "annotation",
        color: zone.id === selectedId ? "#ffffff" : zone.color,
        name: zone.name,
      },
      geometry: zone.geojson,
    })),
  };
}

export function samplesFc(points: SamplePoint[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: points.map((point) => ({
      type: "Feature",
      properties: { name: point.name, color: point.color },
      geometry: { type: "Point", coordinates: [point.lon, point.lat] },
    })),
  };
}
