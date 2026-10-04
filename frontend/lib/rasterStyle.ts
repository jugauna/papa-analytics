import type { Histogram, Layer } from "@/lib/types";

const RAMPS: Record<string, Array<[number, [number, number, number]]>> = {
  rdylgn: [
    [0, [165, 0, 38]],
    [0.25, [244, 109, 67]],
    [0.5, [255, 255, 191]],
    [0.75, [102, 189, 99]],
    [1, [0, 104, 55]],
  ],
  spectral: [
    [0, [158, 1, 66]],
    [0.25, [244, 109, 67]],
    [0.5, [255, 255, 191]],
    [0.75, [102, 194, 165]],
    [1, [94, 79, 162]],
  ],
  viridis: [
    [0, [68, 1, 84]],
    [0.25, [59, 82, 139]],
    [0.5, [33, 145, 140]],
    [0.75, [94, 201, 98]],
    [1, [253, 231, 37]],
  ],
  gray: [
    [0, [20, 20, 20]],
    [1, [245, 245, 245]],
  ],
};

function lerpColor(ramp: Array<[number, [number, number, number]]>, t: number): [number, number, number] {
  const x = Math.min(1, Math.max(0, t));
  let prev = ramp[0];
  for (const stop of ramp) {
    if (x <= stop[0]) {
      const span = stop[0] - prev[0] || 1;
      const u = (x - prev[0]) / span;
      return [
        Math.round(prev[1][0] + (stop[1][0] - prev[1][0]) * u),
        Math.round(prev[1][1] + (stop[1][1] - prev[1][1]) * u),
        Math.round(prev[1][2] + (stop[1][2] - prev[1][2]) * u),
      ];
    }
    prev = stop;
  }
  return ramp[ramp.length - 1][1];
}

function cdfAt(hist: Histogram, value: number): number {
  const total = hist.counts.reduce((sum, count) => sum + count, 0);
  if (!total || hist.bins.length < 2) return 0;
  let acc = 0;
  for (let i = 0; i < hist.counts.length; i++) {
    const lo = hist.bins[i];
    const hi = hist.bins[i + 1];
    if (value >= hi) acc += hist.counts[i];
    else {
      if (value > lo && hi > lo) acc += hist.counts[i] * ((value - lo) / (hi - lo));
      break;
    }
  }
  return acc / total;
}

// TiTiler estira el rango elegido a 0..255 (rescale) y usa el colormap como tabla exacta: un
// valor que no está en la tabla queda transparente. Por eso van los 256 valores (antes eran 17 y
// casi todo el índice salía transparente), cada uno con el color de su lugar en el histograma
// acumulado. Los de fuera de rango ya los resuelve el rescale (sólido) o la expresión (nodata).
// En hexadecimal, para que la dirección de la tesela no pase los 16 KB que acepta uvicorn.
function equalizedColormap(name: string, hist: Histogram, range: [number, number]): Record<string, string> {
  const ramp = RAMPS[name] || RAMPS.rdylgn;
  const span = range[1] - range[0] || 1;
  const hex = (n: number) => n.toString(16).padStart(2, "0");
  const table: Record<string, string> = {};
  for (let index = 0; index <= 255; index++) {
    const value = range[0] + (span * index) / 255;
    const [r, g, b] = lerpColor(ramp, cdfAt(hist, value));
    table[String(index)] = `#${hex(r)}${hex(g)}${hex(b)}`;
  }
  return table;
}

const INDEX_KINDS = new Set(["vari", "tgi", "ndvi", "ndre"]);

export function tileUrl(
  layer: Layer,
  variRange: [number, number],
  colormap: string,
  solid: boolean,
  equalize: boolean,
  histogram: Histogram | null,
  indexKind: string | null,
) {
  let url = layer.tile_url.replace(/bidx=1,2,3/g, "bidx=1&bidx=2&bidx=3");
  if (!INDEX_KINDS.has(layer.kind) || layer.kind !== indexKind) return url;
  const canEqualize = equalize && histogram && histogram.max > histogram.min && histogram.kind === layer.kind;
  if (canEqualize && histogram) {
    url = url.replace(/rescale=[^&]+/, `rescale=${variRange[0]},${variRange[1]}`);
    const cmap = encodeURIComponent(JSON.stringify(equalizedColormap(colormap, histogram, variRange)));
    url = url.replace(/colormap_name=[^&]+/, `colormap=${cmap}`);
    if (!solid) {
      const expr = `where((b1<${variRange[0]})|(b1>${variRange[1]}),-9999,b1)`;
      url += `&expression=${encodeURIComponent(expr)}&nodata=-9999`;
    }
    return url;
  }
  url = url.replace(/rescale=[^&]+/, `rescale=${variRange[0]},${variRange[1]}`);
  url = url.replace(/colormap_name=[^&]+/, `colormap_name=${colormap}`);
  if (!solid) {
    const expr = `where((b1<${variRange[0]})|(b1>${variRange[1]}),-9999,b1)`;
    url += `&expression=${encodeURIComponent(expr)}&nodata=-9999`;
  }
  return url;
}
