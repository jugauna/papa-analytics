import type maplibregl from "maplibre-gl";
import { tileUrl } from "@/lib/rasterStyle";
import type { Histogram, Layer, SamplePoint, Zone } from "@/lib/types";
import { emptyFc, samplesFc, zonesFc } from "./mapGeometry";

/** Zonas, puntos de muestreo y lo que se dibuja, encima de los rasters. */
export function addOverlayLayers(
  map: maplibregl.Map,
  zones: Zone[],
  selectedId: string | null,
  samples: SamplePoint[],
) {
  // Con lo que ya llegó: si las zonas cargaron antes que el mapa, se ven igual.
  map.addSource("zones", { type: "geojson", data: zonesFc(zones, selectedId) });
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
  map.addSource("samples", { type: "geojson", data: samplesFc(samples) });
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

export type RasterStyle = {
  opacity: number;
  curtain: number;
  variRange: [number, number];
  colormap: string;
  solid: boolean;
  equalize: boolean;
  histogram: Histogram | null;
  indexKind: string | null;
};

/** Rearma las capas raster prendidas, siempre por debajo de las zonas. */
export function applyRasterLayers(
  map: maplibregl.Map,
  layers: Layer[],
  visible: Record<string, boolean>,
  { opacity, curtain, variRange, colormap, solid, equalize, histogram, indexKind }: RasterStyle,
) {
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
}
