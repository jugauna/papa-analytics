"""Nombre de archivo para las descargas."""

import re
from urllib.parse import quote


def download_name(name: str, suffix: str, tail: str = "") -> str:
    """ASCII seguro para el disco y para el encabezado. Las comillas o barras del nombre del proyecto no pasan."""
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", name or "").strip("._") or "proyecto"
    return f"{base}{tail}.{suffix}"


def attachment(filename: str) -> str:
    return f"attachment; filename=\"{filename}\"; filename*=UTF-8''{quote(filename)}"
