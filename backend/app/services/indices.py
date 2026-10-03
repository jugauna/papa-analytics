from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.windows import Window

from app.services.cog import to_cog
from app.services.zoning import clip_mask, read_sample
from app.core.errors import UserError

EPS = 1e-6


def _prepare_bands(src: rasterio.io.DatasetReader, window: Window) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    if src.count < 3:
        raise UserError("El ortomosaico necesita al menos 3 bandas RGB")
    r = src.read(1, window=window).astype(np.float32)
    g = src.read(2, window=window).astype(np.float32)
    b = src.read(3, window=window).astype(np.float32)
    mask = np.ones(r.shape, dtype=bool)
    for idx in (1, 2, 3):
        nd = src.nodatavals[idx - 1]
        band = src.read(idx, window=window)
        if nd is not None:
            mask &= band != nd
        mask &= np.isfinite(band)
        mask &= band > 0
    return r, g, b, mask


def _vari(r: np.ndarray, g: np.ndarray, b: np.ndarray, mask: np.ndarray) -> np.ndarray:
    out = np.full(r.shape, np.nan, dtype=np.float32)
    denom = g + r - b
    valid = mask & (np.abs(denom) > EPS)
    out[valid] = (g[valid] - r[valid]) / denom[valid]
    return np.clip(out, -1.0, 1.0)


_MS_FALLBACK = {"G": 1, "R": 2, "RE": 3, "NIR": 4}
_MS_PAIR = {"ndvi": ("NIR", "R"), "ndre": ("NIR", "RE")}


def _band_number(src: rasterio.io.DatasetReader, name: str) -> int:
    wanted = name.upper()
    for index, desc in enumerate(src.descriptions, start=1):
        if (desc or "").strip().upper() == wanted:
            return index
    index = _MS_FALLBACK[wanted]
    if src.count < index:
        raise UserError(f"Falta la banda {wanted} en el multiespectral")
    return index


def _read_pair(src: rasterio.io.DatasetReader, window: Window, high: str, low: str):
    bands = []
    mask = None
    for name in (high, low):
        index = _band_number(src, name)
        data = src.read(index, window=window).astype(np.float32)
        valid = np.isfinite(data)
        nodata = src.nodatavals[index - 1]
        if nodata is not None:
            valid &= data != nodata
        mask = valid if mask is None else mask & valid
        bands.append(data)
    return bands[0], bands[1], mask


def _ratio(high: np.ndarray, low: np.ndarray, mask: np.ndarray) -> np.ndarray:
    out = np.full(high.shape, np.nan, dtype=np.float32)
    denom = high + low
    valid = mask & (np.abs(denom) > EPS)
    out[valid] = (high[valid] - low[valid]) / denom[valid]
    return np.clip(out, -1.0, 1.0)


def _tgi(r: np.ndarray, g: np.ndarray, b: np.ndarray, mask: np.ndarray) -> np.ndarray:
    """Triangular Greenness Index (normalized-ish)."""
    out = np.full(r.shape, np.nan, dtype=np.float32)
    scale = 255.0 if float(np.nanmax(g)) > 1.5 else 1.0
    raw = g - 0.39 * r - 0.61 * b
    valid = mask
    out[valid] = (raw[valid] / scale).astype(np.float32)
    return np.clip(out, -1.0, 1.0)


def compute_index(src_path: str | Path, dst_path: str | Path, kind: str = "vari") -> Path:
    kind = kind.lower()
    if kind not in {"vari", "tgi", "ndvi", "ndre"}:
        raise UserError(f"Índice no soportado: {kind}")

    src_path = Path(src_path)
    raw_path = Path(dst_path).with_name(f"{kind}_raw.tif")
    raw_path.parent.mkdir(parents=True, exist_ok=True)

    with rasterio.open(src_path) as src:
        profile = src.profile.copy()
        nodata = -9999.0
        profile.update(
            driver="GTiff",
            count=1,
            dtype="float32",
            nodata=nodata,
            compress="deflate",
        )
        profile.pop("photometric", None)
        with rasterio.open(raw_path, "w", **profile) as dst:
            pair = _MS_PAIR.get(kind)
            for _, window in src.block_windows(1):
                if pair:
                    high, low, mask = _read_pair(src, window, pair[0], pair[1])
                    data = _ratio(high, low, mask)
                else:
                    r, g, b, mask = _prepare_bands(src, window)
                    data = _vari(r, g, b, mask) if kind == "vari" else _tgi(r, g, b, mask)
                data = np.where(np.isfinite(data), data, nodata).astype(np.float32)
                dst.write(data, 1, window=window)

    cog = to_cog(raw_path, dst_path)
    raw_path.unlink(missing_ok=True)
    return cog


def histogram(
    path: str | Path,
    bins: int = 48,
    vmin: float | None = None,
    vmax: float | None = None,
    clip: dict | None = None,
) -> dict:
    with rasterio.open(path) as src:
        sample, tfm, _, _ = read_sample(src, max_dim=512)
        valid = clip_mask(src, sample, tfm, clip)
        masked = np.ma.masked_invalid(sample)
        masked = np.ma.array(masked, mask=np.ma.getmaskarray(masked) | ~valid)
        finite = np.ma.compressed(masked)
        if finite.size == 0:
            return {
                "bins": [0.0, 1.0],
                "counts": [0],
                "min": 0.0,
                "max": 0.0,
                "mean": 0.0,
                "std": 0.0,
                "visible_mean": 0.0,
                "visible_std": 0.0,
                "clipped": bool(clip),
            }
        lo = float(vmin) if vmin is not None else float(np.percentile(finite, 1))
        hi = float(vmax) if vmax is not None else float(np.percentile(finite, 99))
        if lo == hi:
            hi = lo + 1e-3
        counts, edges = np.histogram(finite, bins=bins, range=(lo, hi))
        visible = finite[(finite >= lo) & (finite <= hi)]
        return {
            "bins": [float(x) for x in edges],
            "counts": [int(x) for x in counts],
            "min": float(np.min(finite)),
            "max": float(np.max(finite)),
            "mean": float(np.mean(finite)),
            "std": float(np.std(finite)),
            "visible_mean": float(np.mean(visible)) if visible.size else 0.0,
            "visible_std": float(np.std(visible)) if visible.size else 0.0,
            "clipped": bool(clip),
        }


def pixel_area_ha(path: str | Path) -> float:
    import math

    with rasterio.open(path) as src:
        px = abs(src.transform.a)
        py = abs(src.transform.e)
        if src.crs and getattr(src.crs, "is_geographic", False):
            lat = (src.bounds.bottom + src.bounds.top) / 2
            meters_x = px * 111_320 * math.cos(math.radians(lat))
            meters_y = py * 110_540
            return (meters_x * meters_y) / 10_000.0
        return (px * py) / 10_000.0


def class_areas(
    path: str | Path,
    classes: list[tuple[str, float, float]],
    clip: dict | None = None,
) -> list[dict]:
    with rasterio.open(path) as src:
        height, width = src.height, src.width
        sample, tfm, _, _ = read_sample(src, max_dim=720)
        valid = clip_mask(src, sample, tfm, clip)
        masked = np.ma.masked_invalid(sample)
        masked = np.ma.array(masked, mask=np.ma.getmaskarray(masked) | ~valid)
        finite = np.ma.compressed(masked)
        factor = (height / max(1, sample.shape[0])) * (width / max(1, sample.shape[1]))
    ha_per_sample = pixel_area_ha(path) * factor
    total = float(finite.size * ha_per_sample)
    rows = []
    for name, lo, hi in classes:
        count = int(np.sum((finite >= lo) & (finite < hi))) if finite.size else 0
        area = count * ha_per_sample
        rows.append(
            {
                "name": name,
                "min": lo,
                "max": hi,
                "area_ha": area,
                "pct": (area / total * 100) if total else 0.0,
            }
        )
    return rows
