from pyproj import CRS, Transformer


def local_projection(geom):
    """Ida y vuelta entre WGS84 y metros alrededor del centro de la geometría."""
    centroid = geom.centroid
    local = CRS.from_proj4(
        f"+proj=aeqd +lat_0={centroid.y} +lon_0={centroid.x} +datum=WGS84 +units=m"
    )
    forward = Transformer.from_crs("EPSG:4326", local, always_xy=True).transform
    inverse = Transformer.from_crs(local, "EPSG:4326", always_xy=True).transform
    return forward, inverse
