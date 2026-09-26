from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.transform import from_bounds

from app.services.cog import to_cog


def write_sample_field(dst_dir: Path) -> tuple[Path, Path]:
    """Create a small RGB + DSM pair (~0.12 ha plot) for demos without a real flight."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    width, height = 600, 450
    # ~40 m x 30 m around a pampa-like lon/lat
    west, south, east, north = -60.72040, -36.81220, -60.71995, -36.81185
    transform = from_bounds(west, south, east, north, width, height)

    yy, xx = np.mgrid[0:height, 0:width]
    field = (xx > 90) & (xx < 510) & (yy > 70) & (yy < 380)

    green = np.full((height, width), 92, dtype=np.uint8)
    red = np.full((height, width), 78, dtype=np.uint8)
    blue = np.full((height, width), 54, dtype=np.uint8)

    # surrounding grass
    green[~field] = 110
    red[~field] = 72
    blue[~field] = 48

    # bare / early potato plot with a wetter patch
    red[field] = 168
    green[field] = 142
    blue[field] = 108
    wet = field & (xx > 280) & (xx < 400) & (yy > 140) & (yy < 280)
    red[wet] = 120
    green[wet] = 128
    blue[wet] = 86

    noise = np.random.default_rng(7).integers(-8, 9, size=(height, width))
    red = np.clip(red.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    green = np.clip(green.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    blue = np.clip(blue.astype(np.int16) + noise, 0, 255).astype(np.uint8)

    rgb_raw = dst_dir / "orthomosaic_raw.tif"
    profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 3,
        "dtype": "uint8",
        "crs": "EPSG:4326",
        "transform": transform,
        "photometric": "RGB",
    }
    with rasterio.open(rgb_raw, "w", **profile) as dst:
        dst.write(red, 1)
        dst.write(green, 2)
        dst.write(blue, 3)

    dsm = np.full((height, width), 82.4, dtype=np.float32)
    dsm[field] = 83.1 + (yy[field] / height) * 0.4
    dsm_raw = dst_dir / "dsm_raw.tif"
    dsm_profile = {
        "driver": "GTiff",
        "height": height,
        "width": width,
        "count": 1,
        "dtype": "float32",
        "crs": "EPSG:4326",
        "transform": transform,
        "nodata": -9999,
    }
    with rasterio.open(dsm_raw, "w", **dsm_profile) as dst:
        dst.write(dsm, 1)

    rgb_cog = to_cog(rgb_raw, dst_dir / "orthomosaic_cog.tif")
    dsm_cog = to_cog(dsm_raw, dst_dir / "dsm_cog.tif")
    rgb_raw.unlink(missing_ok=True)
    dsm_raw.unlink(missing_ok=True)
    return rgb_cog, dsm_cog
