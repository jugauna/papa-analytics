from __future__ import annotations

from pathlib import Path

import numpy as np
import rasterio
from rasterio.warp import transform_bounds
from rio_cogeo.cogeo import cog_translate
from rio_cogeo.profiles import cog_profiles


def project_dir(data_dir: Path, project_id: str) -> Path:
    path = data_dir / "projects" / project_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def to_cog(src_path: str | Path, dst_path: str | Path) -> Path:
    dst = Path(dst_path)
    dst.parent.mkdir(parents=True, exist_ok=True)
    profile = cog_profiles.get("deflate")
    # Un campo grande pasa los 4 GB sin comprimir (CAMPO 2027, tres baterías multiespectrales:
    # 20216 x 15755 x 4 bandas float32) y el TIFF común no llega: GDAL fallaba sin explicar.
    profile.update(BIGTIFF="IF_SAFER")
    cog_translate(
        str(src_path),
        str(dst),
        profile,
        in_memory=False,
        quiet=True,
        web_optimized=False,
        forward_band_tags=True,
    )
    return dst


def inspect_raster(path: str | Path) -> dict:
    with rasterio.open(path) as src:
        bounds = src.bounds
        crs = src.crs
        if crs and crs.to_string() != "EPSG:4326":
            wgs = transform_bounds(crs, "EPSG:4326", *bounds, densify_pts=21)
        elif crs:
            wgs = (bounds.left, bounds.bottom, bounds.right, bounds.top)
        else:
            wgs = (bounds.left, bounds.bottom, bounds.right, bounds.top)

        sample = src.read(
            indexes=list(range(1, min(src.count, 3) + 1)),
            out_shape=(
                min(src.count, 3),
                min(src.height, 256),
                min(src.width, 256),
            ),
            masked=True,
        )
        finite = np.ma.compressed(np.ma.masked_invalid(sample.astype("float32")))
        if finite.size == 0:
            vmin, vmax = 0.0, 1.0
        else:
            vmin = float(np.percentile(finite, 2))
            vmax = float(np.percentile(finite, 98))
            if vmin == vmax:
                vmax = vmin + 1

        return {
            "crs": crs.to_string() if crs else "",
            "west": float(wgs[0]),
            "south": float(wgs[1]),
            "east": float(wgs[2]),
            "north": float(wgs[3]),
            "width": src.width,
            "height": src.height,
            "band_count": src.count,
            "value_min": vmin,
            "value_max": vmax,
        }


def titiler_file_url(backend_public_url: str, project_id: str, filename: str) -> str:
    from app.services.auth import file_access_token

    path = f"/files/projects/{project_id}/{filename}"
    token = file_access_token(path)
    return f"{backend_public_url.rstrip('/')}{path}?token={token}"


def tile_template(titiler_public_hint: str, file_url: str, extra: str = "") -> str:
    qs = f"url={file_url}"
    if extra:
        qs = f"{qs}&{extra}"
    return f"{titiler_public_hint.rstrip('/')}/cog/tiles/WebMercatorQuad/{{z}}/{{x}}/{{y}}.png?{qs}"
