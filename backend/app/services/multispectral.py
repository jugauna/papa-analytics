from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import rasterio
from rasterio.enums import ColorInterp

BAND_ORDER = ("green", "red", "rededge", "nir")
BAND_LABELS = {"green": "G", "red": "R", "rededge": "RE", "nir": "NIR"}
NODATA = -9999.0

_ALIASES = {
    "g": "green",
    "green": "green",
    "r": "red",
    "red": "red",
    "re": "rededge",
    "rededge": "rededge",
    "nir": "nir",
    "nearinfrared": "nir",
    "infrared": "nir",
}


def band_key(description: str | None) -> str | None:
    text = re.sub(r"[^a-z]", "", (description or "").lower())
    return _ALIASES.get(text)


def band_map(src: rasterio.io.DatasetReader) -> tuple[dict[str, int], int | None]:
    found: dict[str, int] = {}
    alpha = None
    for index in range(1, src.count + 1):
        description = src.descriptions[index - 1]
        if src.colorinterp[index - 1] == ColorInterp.alpha or (description or "").lower() == "alpha":
            alpha = index
            continue
        key = band_key(description)
        if key and key not in found:
            found[key] = index
    missing = [BAND_LABELS[key] for key in BAND_ORDER if key not in found]
    if missing:
        names = [src.descriptions[i] or f"banda {i + 1}" for i in range(src.count)]
        raise RuntimeError(f"Faltan las bandas {', '.join(missing)}. ODM devolvió: {', '.join(names)}")
    return found, alpha


def normalize_multispectral(src_path: str | Path, dst_path: str | Path) -> Path:
    dst = Path(dst_path)
    with rasterio.open(src_path) as src:
        found, alpha = band_map(src)
        profile = src.profile.copy()
        profile.update(
            driver="GTiff",
            count=len(BAND_ORDER),
            dtype="float32",
            nodata=NODATA,
            compress="deflate",
            tiled=True,
            blockxsize=512,
            blockysize=512,
            BIGTIFF="IF_SAFER",
        )
        profile.pop("photometric", None)
        src_nodata = src.nodata
        with rasterio.open(dst, "w", **profile) as out:
            for _, window in src.block_windows(1):
                valid = None
                if alpha:
                    valid = src.read(alpha, window=window) > 0
                for position, key in enumerate(BAND_ORDER, start=1):
                    data = src.read(found[key], window=window).astype(np.float32)
                    mask = np.isfinite(data)
                    if src_nodata is not None:
                        mask &= data != src_nodata
                    if valid is not None:
                        mask &= valid
                    out.write(np.where(mask, data, NODATA).astype(np.float32), position, window=window)
            for position, key in enumerate(BAND_ORDER, start=1):
                out.set_band_description(position, BAND_LABELS[key])
    return dst


def band_percentiles(path: str | Path, bands: tuple[int, ...] = (4, 2, 1)) -> tuple[float, float]:
    with rasterio.open(path) as src:
        height = min(src.height, 512)
        width = max(1, int(round(src.width * height / max(src.height, 1))))
        sample = src.read(list(bands), out_shape=(len(bands), height, width), masked=True).astype("float32")
    finite = np.ma.compressed(np.ma.masked_invalid(sample))
    if finite.size == 0:
        return 0.0, 1.0
    lo, hi = float(np.percentile(finite, 2)), float(np.percentile(finite, 98))
    return lo, hi if hi > lo else lo + 1e-3
