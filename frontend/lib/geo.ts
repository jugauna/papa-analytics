/** Geometría sobre el elipsoide para medir lo que se dibuja en el mapa. */

export function geodesicAreaM2(ring: [number, number][]): number {
  if (ring.length < 3) return 0;
  const R = 6378137;
  let area = 0;
  for (let i = 0; i < ring.length; i += 1) {
    const [x1, y1] = ring[i];
    const [x2, y2] = ring[(i + 1) % ring.length];
    area +=
      ((x2 * Math.PI) / 180 - (x1 * Math.PI) / 180) *
      (2 + Math.sin((y1 * Math.PI) / 180) + Math.sin((y2 * Math.PI) / 180));
  }
  return Math.abs((area * R * R) / 2);
}

export function geodesicDistanceM(a: [number, number], b: [number, number]): number {
  const R = 6378137;
  const toRad = (d: number) => (d * Math.PI) / 180;
  const φ1 = toRad(a[1]);
  const φ2 = toRad(b[1]);
  const dφ = φ2 - φ1;
  const dλ = toRad(b[0] - a[0]);
  const h = Math.sin(dφ / 2) ** 2 + Math.cos(φ1) * Math.cos(φ2) * Math.sin(dλ / 2) ** 2;
  return 2 * R * Math.asin(Math.min(1, Math.sqrt(h)));
}

export function geodesicDestination(
  origin: [number, number],
  bearingDeg: number,
  distanceM: number,
): [number, number] {
  const R = 6378137;
  const δ = distanceM / R;
  const θ = (bearingDeg * Math.PI) / 180;
  const φ1 = (origin[1] * Math.PI) / 180;
  const λ1 = (origin[0] * Math.PI) / 180;
  const φ2 = Math.asin(Math.sin(φ1) * Math.cos(δ) + Math.cos(φ1) * Math.sin(δ) * Math.cos(θ));
  const λ2 =
    λ1 +
    Math.atan2(Math.sin(θ) * Math.sin(δ) * Math.cos(φ1), Math.cos(δ) - Math.sin(φ1) * Math.sin(φ2));
  return [((((λ2 * 180) / Math.PI + 540) % 360) - 180), (φ2 * 180) / Math.PI];
}

export function geodesicCircle(
  center: [number, number],
  radiusM: number,
  steps = 64,
): GeoJSON.Polygon {
  const ring: [number, number][] = [];
  for (let i = 0; i <= steps; i += 1) {
    ring.push(geodesicDestination(center, (i / steps) * 360, radiusM));
  }
  return { type: "Polygon", coordinates: [ring] };
}

export function ringRadiusM(ring: [number, number][]): number {
  if (ring.length < 4) return 0;
  const n = ring.length - 1;
  let lon = 0;
  let lat = 0;
  for (let i = 0; i < n; i += 1) {
    lon += ring[i][0];
    lat += ring[i][1];
  }
  return geodesicDistanceM([lon / n, lat / n], ring[0]);
}
