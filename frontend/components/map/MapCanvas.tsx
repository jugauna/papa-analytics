"use client";

import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { geodesicAreaM2, geodesicCircle, geodesicDistanceM } from "@/lib/api";
import { tileUrl } from "@/lib/rasterStyle";
import type { DrawTool, Histogram, Layer, SamplePoint, Zone } from "@/lib/types";
import { DrawHud, fmtHectares, fmtMeters, openRing, type HudEdge, type HudModel } from "./DrawHud";

type Props = {
  layers: Layer[];
  zones: Zone[];
  visible: Record<string, boolean>;
  opacity: number;
  tool: DrawTool;
  selectedZoneId: string | null;
  onSelectZone: (id: string | null) => void;
  draftGeom: GeoJSON.Polygon | null;
  onDraft: (geom: GeoJSON.Polygon | null) => void;
  onCancelDraft: () => void;
  onUpdateZone?: (id: string, geom: GeoJSON.Polygon) => void;
  variRange: [number, number];
  indexKind: string | null;
  colormap: string;
  solid: boolean;
  equalize: boolean;
  histogram: Histogram | null;
  curtain?: number;
  samples?: SamplePoint[];
};

const emptyHud: HudModel = {
  show: false,
  area: null,
  edges: [],
  canConfirm: false,
  ruler: true,
};

export const MapCanvas = forwardRef<{ capture: () => string | null }, Props>(function MapCanvas(
  {
    layers,
    zones,
    visible,
    opacity,
    tool,
    selectedZoneId,
    onSelectZone,
    draftGeom,
    onDraft,
    onCancelDraft,
    onUpdateZone,
    variRange,
    indexKind,
    colormap,
    solid,
    equalize,
    histogram,
    curtain = 0.75,
    samples = [],
  },
  ref,
) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const toolRef = useRef(tool);
  const polyClicks = useRef<[number, number][]>([]);
  const cursorRef = useRef<[number, number] | null>(null);
  const closedRef = useRef(false);
  const rectStart = useRef<[number, number] | null>(null);
  const circleCenter = useRef<[number, number] | null>(null);
  const dragIdx = useRef<number | null>(null);
  const dragZoneId = useRef<string | null>(null);
  const zoneEdit = useRef<[number, number][] | null>(null);
  const dragged = useRef(false);
  const fittedId = useRef<string | null>(null);
  const readyRef = useRef(false);
  const rulerRef = useRef(true);
  const draftRef = useRef(draftGeom);
  const zonesRef = useRef(zones);
  const selectedRef = useRef(selectedZoneId);
  const onDraftRef = useRef(onDraft);
  const onSelectRef = useRef(onSelectZone);
  const onCancelRef = useRef(onCancelDraft);
  const onUpdateZoneRef = useRef(onUpdateZone);
  const [hud, setHud] = useState<HudModel>(emptyHud);
  const [ruler, setRuler] = useState(true);

  draftRef.current = draftGeom;
  zonesRef.current = zones;
  const samplesRef = useRef(samples);
  samplesRef.current = samples;
  selectedRef.current = selectedZoneId;
  onDraftRef.current = onDraft;
  onSelectRef.current = onSelectZone;
  onCancelRef.current = onCancelDraft;
  onUpdateZoneRef.current = onUpdateZone;
  rulerRef.current = ruler;

  useImperativeHandle(ref, () => ({
    capture: () => mapRef.current?.getCanvas().toDataURL("image/png") ?? null,
  }));

  function activeRing(): [number, number][] {
    if (polyClicks.current.length) return polyClicks.current;
    return openRing(draftRef.current);
  }

  function publishRing(pts: [number, number][]) {
    polyClicks.current = pts;
    if (pts.length >= 3) onDraftRef.current(ringToPolygon([...pts, pts[0]]));
    else if (pts.length === 2) onDraftRef.current(ringToPolygon([pts[0], pts[1], pts[1], pts[0]]));
    else onDraftRef.current(null);
    refreshDraw();
  }

  function setCursorStyle() {
    const canvas = mapRef.current?.getCanvas();
    if (!canvas) return;
    const drawing = toolRef.current !== "pan";
    canvas.style.cursor = drawing ? "crosshair" : "";
  }

  function refreshDraw() {
    const map = mapRef.current;
    if (!map?.getSource("draft")) return;

    const drawing = toolRef.current !== "pan" || Boolean(draftRef.current);
    const pts = activeRing();
    const cursor = !closedRef.current && toolRef.current === "polygon" ? cursorRef.current : null;
    const rubber =
      cursor && pts.length
        ? ([pts[pts.length - 1], cursor] as [number, number][])
        : [];

    const previewPts = cursor && pts.length && toolRef.current === "polygon" ? [...pts, cursor] : pts;
    const closedPoly = previewPts.length >= 3 ? ringToPolygon([...previewPts, previewPts[0]]) : null;
    const lineCoords =
      pts.length >= 2
        ? closedRef.current || toolRef.current !== "polygon"
          ? [...pts, pts[0]]
          : pts
        : [];

    (map.getSource("draft") as maplibregl.GeoJSONSource).setData(
      closedPoly
        ? {
            type: "FeatureCollection",
            features: [{ type: "Feature", properties: {}, geometry: closedPoly }],
          }
        : emptyFc(),
    );
    if (map.getSource("draft-line-src")) {
      (map.getSource("draft-line-src") as maplibregl.GeoJSONSource).setData(
        lineCoords.length >= 2
          ? {
              type: "FeatureCollection",
              features: [
                {
                  type: "Feature",
                  properties: {},
                  geometry: { type: "LineString", coordinates: lineCoords },
                },
              ],
            }
          : emptyFc(),
      );
    }
    if (map.getSource("rubber")) {
      (map.getSource("rubber") as maplibregl.GeoJSONSource).setData(
        rubber.length === 2
          ? {
              type: "FeatureCollection",
              features: [
                {
                  type: "Feature",
                  properties: {},
                  geometry: { type: "LineString", coordinates: rubber },
                },
              ],
            }
          : emptyFc(),
      );
    }

    const vertPts = toolRef.current === "circle" && pts.length > 8 ? [] : pts;
    setPointSource(map, "draft-verts", vertPts);
    const mids: { pt: [number, number]; index: number }[] = [];
    if (vertPts.length >= 2) {
      const n = vertPts.length;
      const loop = closedRef.current || vertPts.length >= 3;
      const count = loop ? n : n - 1;
      for (let i = 0; i < count; i += 1) {
        const a = vertPts[i];
        const b = vertPts[(i + 1) % n];
        mids.push({ pt: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], index: i });
      }
    }
    setMidSource(map, "draft-mids", mids);

    const zone = zonesRef.current.find((z) => z.id === selectedRef.current);
    const zoneRing =
      zoneEdit.current ||
      (!draftRef.current && toolRef.current === "pan" && zone && zone.geojson.type === "Polygon"
        ? openRing(zone.geojson)
        : []);
    setPointSource(map, "edit-verts", zoneRing);
    const zoneMids: { pt: [number, number]; index: number }[] = [];
    for (let i = 0; i < zoneRing.length; i += 1) {
      const a = zoneRing[i];
      const b = zoneRing[(i + 1) % zoneRing.length];
      zoneMids.push({ pt: [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], index: i });
    }
    setMidSource(map, "edit-mids", zoneMids);

    if (map.getSource("draft-center")) {
      (map.getSource("draft-center") as maplibregl.GeoJSONSource).setData(emptyFc());
    }

    const measureRing = zoneRing.length ? zoneRing : pts;
    setHud(
      buildHud(
        map,
        measureRing,
        drawing && (pts.length > 0 || zoneRing.length > 0),
        rulerRef.current,
        !closedRef.current && toolRef.current === "polygon" ? cursor : null,
      ),
    );
  }

  useEffect(() => {
    toolRef.current = tool;
    const map = mapRef.current;
    if (tool === "pan") {
      rectStart.current = null;
      circleCenter.current = null;
      map?.doubleClickZoom.enable();
      if (!polyClicks.current.length && draftRef.current) {
        polyClicks.current = openRing(draftRef.current);
        closedRef.current = true;
      }
    } else {
      map?.doubleClickZoom.disable();
      closedRef.current = false;
    }
    setCursorStyle();
    refreshDraw();
  }, [tool]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {
          esri: {
            type: "raster",
            tiles: [
              "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            ],
            tileSize: 256,
            minzoom: 0,
            maxzoom: 18,
            attribution: "Esri",
          },
        },
        layers: [{ id: "esri", type: "raster", source: "esri" }],
      },
      center: [-60.72, -36.812],
      zoom: 15,
      maxZoom: 22,
      preserveDrawingBuffer: true,
    });
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ maxWidth: 120, unit: "metric" }), "bottom-right");
    map.on("load", () => {
      readyRef.current = true;
      map.addSource("zones", { type: "geojson", data: emptyFc() });
      map.addLayer({
        id: "zones-fill",
        type: "fill",
        source: "zones",
        paint: {
          "fill-color": ["get", "color"],
          "fill-opacity": ["match", ["get", "role"], "boundary", 0.05, "exclusion", 0.35, "still_green", 0.45, "vari_class", 0.4, 0.28],
        },
      });
      map.addLayer({
        id: "zones-line",
        type: "line",
        source: "zones",
        paint: {
          "line-color": ["match", ["get", "role"], "boundary", "#ffffff", "exclusion", "#f97316", "still_green", "#22c55e", ["get", "color"]],
          "line-width": ["match", ["get", "role"], "boundary", 3, 2],
        },
      });
      map.addSource("samples", { type: "geojson", data: samplesFc(samplesRef.current) });
      map.addLayer({
        id: "samples",
        type: "circle",
        source: "samples",
        paint: {
          "circle-radius": 6,
          "circle-color": ["get", "color"],
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
        },
      });
      map.addSource("draft", { type: "geojson", data: emptyFc() });
      map.addLayer({
        id: "draft-fill",
        type: "fill",
        source: "draft",
        paint: { "fill-color": "#f472b6", "fill-opacity": 0.22 },
      });
      map.addSource("draft-line-src", { type: "geojson", data: emptyFc() });
      map.addLayer({
        id: "draft-line",
        type: "line",
        source: "draft-line-src",
        paint: { "line-color": "#ffffff", "line-width": 2 },
      });
      map.addSource("rubber", { type: "geojson", data: emptyFc() });
      map.addLayer({
        id: "rubber-line",
        type: "line",
        source: "rubber",
        paint: { "line-color": "#ef4444", "line-width": 2 },
      });
      map.addSource("draft-center", { type: "geojson", data: emptyFc() });
      map.addLayer({
        id: "draft-center",
        type: "circle",
        source: "draft-center",
        paint: {
          "circle-radius": 5,
          "circle-color": "#ffffff",
          "circle-stroke-color": "#f472b6",
          "circle-stroke-width": 2,
        },
      });
      addHandleLayers(map, "draft-verts", "draft-mids", 7);
      addHandleLayers(map, "edit-verts", "edit-mids", 7);
    });

    map.on("click", (e) => {
      if (dragged.current) {
        dragged.current = false;
        return;
      }
      const current = toolRef.current;
      if (current === "polygon") {
        const pts = [...activeRing()];
        const firstHit = hitNear(map, e.point, "draft-verts", 16);
        if (!closedRef.current && firstHit === 0 && pts.length >= 3) {
          closedRef.current = true;
          publishRing(pts);
          return;
        }
        const mid = hit(map, e.point, "draft-mids");
        if (mid != null) {
          const next = pts[(mid + 1) % pts.length];
          const inserted: [number, number] = [
            (pts[mid][0] + next[0]) / 2,
            (pts[mid][1] + next[1]) / 2,
          ];
          pts.splice(mid + 1, 0, inserted);
          publishRing(pts);
          return;
        }
        if (hit(map, e.point, "draft-verts") != null) return;
        if (closedRef.current) return;
        publishRing([...pts, [e.lngLat.lng, e.lngLat.lat]]);
        return;
      }
      if (current === "pan") {
        const zoneMid = hit(map, e.point, "edit-mids");
        const zone = zonesRef.current.find((z) => z.id === selectedRef.current);
        if (zoneMid != null && zone && zone.geojson.type === "Polygon") {
          const pts = openRing(zone.geojson);
          const next = pts[(zoneMid + 1) % pts.length];
          pts.splice(zoneMid + 1, 0, [
            (pts[zoneMid][0] + next[0]) / 2,
            (pts[zoneMid][1] + next[1]) / 2,
          ]);
          onUpdateZoneRef.current?.(zone.id, ringToPolygon([...pts, pts[0]]));
          return;
        }
        if (hit(map, e.point, "edit-verts") != null) return;
        const feats = map.queryRenderedFeatures(e.point, { layers: ["zones-fill"] });
        onSelectRef.current(feats[0]?.properties?.id ?? null);
      }
    });

    map.on("dblclick", (e) => {
      if (toolRef.current !== "polygon") return;
      e.preventDefault();
      const pts = activeRing();
      if (pts.length >= 3) {
        closedRef.current = true;
        publishRing(pts);
      }
    });

    map.on("contextmenu", (e) => {
      if (toolRef.current !== "polygon" || closedRef.current) return;
      e.preventDefault();
      const pts = activeRing();
      if (!pts.length) return;
      publishRing(pts.slice(0, -1));
    });

    map.on("mousedown", (e) => {
      const current = toolRef.current;
      const draftHit = current !== "pan" || draftRef.current ? hit(map, e.point, "draft-verts") : null;
      if (draftHit != null) {
        dragIdx.current = draftHit;
        dragZoneId.current = null;
        dragged.current = false;
        map.dragPan.disable();
        return;
      }
      if (current === "pan") {
        const zoneHit = hit(map, e.point, "edit-verts");
        if (zoneHit != null && selectedRef.current) {
          const zone = zonesRef.current.find((z) => z.id === selectedRef.current);
          if (zone && zone.geojson.type === "Polygon") {
            dragIdx.current = zoneHit;
            dragZoneId.current = selectedRef.current;
            zoneEdit.current = openRing(zone.geojson);
            dragged.current = false;
            map.dragPan.disable();
            return;
          }
        }
      }
      if (current === "rectangle") {
        rectStart.current = [e.lngLat.lng, e.lngLat.lat];
        map.dragPan.disable();
        return;
      }
      if (current === "circle") {
        circleCenter.current = [e.lngLat.lng, e.lngLat.lat];
        map.dragPan.disable();
      }
    });

    map.on("mousemove", (e) => {
      const pt: [number, number] = [e.lngLat.lng, e.lngLat.lat];
      cursorRef.current = pt;
      setCursorStyle();
      if (dragIdx.current != null) {
        dragged.current = true;
        if (dragZoneId.current && zoneEdit.current) {
          zoneEdit.current[dragIdx.current] = pt;
          refreshDraw();
        } else {
          const pts = [...activeRing()];
          pts[dragIdx.current] = pt;
          publishRing(pts);
        }
        return;
      }
      const current = toolRef.current;
      if (current === "polygon") {
        refreshDraw();
        return;
      }
      if (current === "rectangle" && rectStart.current) {
        const geom = rectPolygon(rectStart.current, pt);
        onDraftRef.current(geom);
        polyClicks.current = openRing(geom);
        refreshDraw();
        return;
      }
      if (current === "circle" && circleCenter.current) {
        const radius = geodesicDistanceM(circleCenter.current, pt);
        if (radius >= 2) {
          const geom = geodesicCircle(circleCenter.current, radius);
          onDraftRef.current(geom);
          polyClicks.current = openRing(geom);
          refreshDraw();
        }
      }
    });

    map.on("mouseup", (e) => {
      const pt: [number, number] = [e.lngLat.lng, e.lngLat.lat];
      if (dragIdx.current != null) {
        if (dragZoneId.current && zoneEdit.current && zoneEdit.current.length >= 3) {
          const pts = zoneEdit.current;
          onUpdateZoneRef.current?.(dragZoneId.current, ringToPolygon([...pts, pts[0]]));
        }
        dragIdx.current = null;
        dragZoneId.current = null;
        zoneEdit.current = null;
        map.dragPan.enable();
        return;
      }
      const current = toolRef.current;
      if (current === "rectangle" && rectStart.current) {
        const geom = rectPolygon(rectStart.current, pt);
        onDraftRef.current(geom);
        polyClicks.current = openRing(geom);
        closedRef.current = true;
        rectStart.current = null;
        map.dragPan.enable();
        refreshDraw();
        return;
      }
      if (current === "circle" && circleCenter.current) {
        const radius = geodesicDistanceM(circleCenter.current, pt);
        if (radius >= 2) {
          const geom = geodesicCircle(circleCenter.current, radius);
          onDraftRef.current(geom);
          polyClicks.current = openRing(geom);
          closedRef.current = true;
        }
        circleCenter.current = null;
        map.dragPan.enable();
        refreshDraw();
      }
    });

    map.on("move", () => refreshDraw());
    mapRef.current = map;
    const ro = new ResizeObserver(() => map.resize());
    if (containerRef.current) ro.observe(containerRef.current);
    return () => {
      ro.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      if (!map.getLayer("zones-fill")) {
        map.once("idle", apply);
        return;
      }
      const kinds = ["orthomosaic", "multispectral", "dsm", "vari", "tgi", "ndvi", "ndre", "difference"] as const;
      for (const kind of kinds) {
        const layer = layers.find((item) => item.kind === kind);
        const sourceId = `raster-${kind}`;
        const layerId = `raster-${kind}`;
        if (map.getLayer(layerId)) map.removeLayer(layerId);
        if (map.getSource(sourceId)) map.removeSource(sourceId);
        if (!layer || !visible[kind]) continue;
        map.addSource(sourceId, {
          type: "raster",
          tiles: [tileUrl(layer, variRange, colormap, solid, equalize, histogram, indexKind)],
          tileSize: 256,
          bounds: layer.bounds,
          minzoom: 0,
          maxzoom: 22,
        });
        map.addLayer(
          {
            id: layerId,
            type: "raster",
            source: sourceId,
            paint: {
              "raster-opacity":
                kind === "difference"
                  ? curtain
                  : kind === "orthomosaic" && (visible.vari || visible.tgi || visible.ndvi || visible.ndre)
                  ? 0.55
                  : opacity,
            },
          },
          "zones-fill",
        );
      }
      const rgb = layers.find((l) => l.kind === "orthomosaic");
      if (rgb && fittedId.current !== rgb.id) {
        map.fitBounds(
          [
            [rgb.bounds[0], rgb.bounds[1]],
            [rgb.bounds[2], rgb.bounds[3]],
          ],
          { padding: 48, duration: 600 },
        );
        fittedId.current = rgb.id;
      }
    };
    if (map.isStyleLoaded() && readyRef.current) apply();
    else map.once("load", apply);
  }, [layers, visible, opacity, curtain, variRange, indexKind, colormap, solid, equalize, histogram]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.getSource("zones")) return;
    (map.getSource("zones") as maplibregl.GeoJSONSource).setData({
      type: "FeatureCollection",
      features: zones.map((zone) => ({
        type: "Feature",
        properties: {
          id: zone.id,
          role: zone.role || "annotation",
          color: zone.id === selectedZoneId ? "#ffffff" : zone.color,
          name: zone.name,
        },
        geometry: zone.geojson,
      })),
    });
    refreshDraw();
  }, [zones, selectedZoneId]);

  useEffect(() => {
    const source = mapRef.current?.getSource("samples") as maplibregl.GeoJSONSource | undefined;
    source?.setData(samplesFc(samples));
  }, [samples]);

  useEffect(() => {
    if (!draftGeom) {
      if (toolRef.current === "pan") polyClicks.current = [];
      closedRef.current = false;
    } else if (!polyClicks.current.length) {
      polyClicks.current = openRing(draftGeom);
    }
    refreshDraw();
  }, [draftGeom]);

  function cancelDraw() {
    polyClicks.current = [];
    closedRef.current = false;
    cursorRef.current = null;
    onDraftRef.current(null);
    onCancelRef.current();
    refreshDraw();
  }

  function confirmDraw() {
    const pts = activeRing();
    if (pts.length < 3) return;
    closedRef.current = true;
    publishRing(pts);
  }

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      <DrawHud
        hud={hud}
        onCancel={cancelDraw}
        onConfirm={confirmDraw}
        onToggleRuler={() => {
          setRuler((v) => {
            rulerRef.current = !v;
            return !v;
          });
          requestAnimationFrame(() => refreshDraw());
        }}
      />
    </div>
  );
});

function emptyFc(): GeoJSON.FeatureCollection {
  return { type: "FeatureCollection", features: [] };
}

function ringToPolygon(ring: [number, number][]): GeoJSON.Polygon {
  return { type: "Polygon", coordinates: [ring] };
}

function rectPolygon(a: [number, number], b: [number, number]): GeoJSON.Polygon {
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

function addHandleLayers(map: maplibregl.Map, verts: string, mids: string, radius: number) {
  map.addSource(verts, { type: "geojson", data: emptyFc() });
  map.addLayer({
    id: verts,
    type: "circle",
    source: verts,
    paint: {
      "circle-radius": radius,
      "circle-color": "#ffffff",
      "circle-stroke-color": "#111113",
      "circle-stroke-width": 2,
    },
  });
  map.addSource(mids, { type: "geojson", data: emptyFc() });
  map.addLayer({
    id: mids,
    type: "circle",
    source: mids,
    paint: {
      "circle-radius": 5,
      "circle-color": "#ffffff",
      "circle-stroke-color": "#3b82f6",
      "circle-stroke-width": 2,
    },
  });
}

function setPointSource(map: maplibregl.Map, id: string, pts: [number, number][]) {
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

function setMidSource(map: maplibregl.Map, id: string, mids: { pt: [number, number]; index: number }[]) {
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

function hit(map: maplibregl.Map, point: maplibregl.Point, layer: string): number | null {
  if (!map.getLayer(layer)) return null;
  const feats = map.queryRenderedFeatures(point, { layers: [layer] });
  const idx = feats[0]?.properties?.index;
  return idx == null ? null : Number(idx);
}

function hitNear(map: maplibregl.Map, point: maplibregl.Point, layer: string, pad: number): number | null {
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

function buildHud(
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

function samplesFc(points: SamplePoint[]): GeoJSON.FeatureCollection {
  return {
    type: "FeatureCollection",
    features: points.map((point) => ({
      type: "Feature",
      properties: { name: point.name, color: point.color },
      geometry: { type: "Point", coordinates: [point.lon, point.lat] },
    })),
  };
}
