"use client";

import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from "react";
import { geodesicCircle, geodesicDistanceM } from "@/lib/geo";
import type { DrawTool, Histogram, Layer, SamplePoint, Zone } from "@/lib/types";
import { DrawHud, openRing, type HudModel } from "./DrawHud";
import {
  buildHud,
  emptyFc,
  emptyHud,
  hit,
  hitNear,
  rectPolygon,
  ringToPolygon,
  samplesFc,
  setMidSource,
  setPointSource,
  zonesFc,
} from "./mapGeometry";
import { addOverlayLayers, applyRasterLayers } from "./mapLayers";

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
  satellite?: boolean;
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
    satellite = true,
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
  // true desde el primer "load". isStyleLoaded() vuelve a false mientras bajan teselas y el
  // "load" no se repite: esperar a ninguno de los dos dejaba cambios sin aplicar.
  const readyRef = useRef(false);
  const applyRastersRef = useRef<() => void>(() => undefined);
  const satelliteRef = useRef(satellite);
  satelliteRef.current = satellite;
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
      addOverlayLayers(map, zonesRef.current, selectedRef.current, samplesRef.current);
      showSatellite(map, satelliteRef.current);
      applyRastersRef.current();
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
      applyRasterLayers(map, layers, visible, { opacity, curtain, variRange, colormap, solid, equalize, histogram, indexKind });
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
    applyRastersRef.current = apply;
    if (readyRef.current) apply();
  }, [layers, visible, opacity, curtain, variRange, indexKind, colormap, solid, equalize, histogram]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map?.getSource("zones")) return;
    (map.getSource("zones") as maplibregl.GeoJSONSource).setData(zonesFc(zones, selectedZoneId));
    refreshDraw();
  }, [zones, selectedZoneId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    showSatellite(map, satellite);
  }, [satellite]);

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

/** Con opacidad y no con visibility: así las teselas siguen bajando y volver a prenderlo es instantáneo. */
function showSatellite(map: maplibregl.Map, on: boolean) {
  map.setPaintProperty("esri", "raster-opacity", on ? 1 : 0);
  map.setPaintProperty("esri", "raster-opacity-transition", { duration: 0, delay: 0 });
}
