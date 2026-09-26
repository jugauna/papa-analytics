from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

import httpx

log = logging.getLogger("weather")

WMO = {
    0: "Despejado",
    1: "Mayormente despejado",
    2: "Parcialmente nublado",
    3: "Nublado",
    45: "Niebla",
    48: "Niebla",
    51: "Llovizna",
    53: "Llovizna",
    55: "Llovizna",
    61: "Lluvia",
    63: "Lluvia",
    65: "Lluvia intensa",
    71: "Nieve",
    80: "Chubascos",
    81: "Chubascos",
    82: "Chubascos",
    95: "Tormenta",
    96: "Tormenta",
    99: "Tormenta",
}

SKY_ALIASES = {
    "soleado": "Despejado",
    "despejado": "Despejado",
    "parcial": "Parcialmente nublado",
    "parcialmente nublado": "Parcialmente nublado",
    "nublado": "Nublado",
    "lluvia": "Lluvia",
    "lluvioso": "Lluvia",
    "viento": "Ventoso",
    "tormenta": "Tormenta",
}


def normalize_sky(value: str | None) -> str:
    if not value:
        return ""
    key = value.strip().lower()
    return SKY_ALIASES.get(key, value.strip())


def _wmo_label(code: int | None) -> str:
    if code is None:
        return ""
    if code in WMO:
        return WMO[code]
    if code <= 3:
        return "Nublado"
    if 50 <= code < 70:
        return "Lluvia"
    if 80 <= code < 90:
        return "Chubascos"
    if code >= 95:
        return "Tormenta"
    return "Variable"


def _pick_hour(hourly: dict, when: datetime) -> dict:
    times = hourly.get("time") or []
    if not times:
        return {}
    target = when.strftime("%Y-%m-%dT%H:00")
    try:
        idx = times.index(target)
    except ValueError:
        idx = min(range(len(times)), key=lambda i: abs(len(times) // 2 - i))
        for i, stamp in enumerate(times):
            if stamp[:13] == target[:13]:
                idx = i
                break
    return {key: (values[idx] if isinstance(values, list) and idx < len(values) else None) for key, values in hourly.items()}


def _parse_payload(payload: dict, when: datetime, lat: float, lon: float, source: str) -> dict | None:
    hourly = payload.get("hourly") or {}
    row = _pick_hour(hourly, when)
    if not row:
        return None
    code = row.get("weather_code")
    if code is not None:
        try:
            code = int(code)
        except (TypeError, ValueError):
            code = None
    wind = row.get("wind_speed_10m")
    return {
        "date": when.strftime("%Y-%m-%d"),
        "hour": (row.get("time") or "")[-5:],
        "temperature_c": row.get("temperature_2m"),
        "humidity": row.get("relative_humidity_2m"),
        "precipitation_mm": row.get("precipitation"),
        "cloud_cover": row.get("cloud_cover"),
        "wind_kmh": wind,
        "weather_code": code,
        "label": _wmo_label(code),
        "source": source,
        "lat": lat,
        "lon": lon,
    }


def fetch_weather(lat: float, lon: float, when: datetime) -> dict | None:
    art = timezone(timedelta(hours=-3))
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    local = when.astimezone(art)
    day = local.strftime("%Y-%m-%d")
    params = {
        "latitude": f"{lat:.5f}",
        "longitude": f"{lon:.5f}",
        "start_date": day,
        "end_date": day,
        "hourly": "temperature_2m,relative_humidity_2m,precipitation,cloud_cover,wind_speed_10m,weather_code",
        "timezone": "America/Argentina/Buenos_Aires",
        "wind_speed_unit": "kmh",
    }
    urls = (
        "https://archive-api.open-meteo.com/v1/archive",
        "https://api.open-meteo.com/v1/forecast",
    )
    for url in urls:
        try:
            with httpx.Client(timeout=12.0) as client:
                res = client.get(url, params=params)
                res.raise_for_status()
                parsed = _parse_payload(res.json(), local, lat, lon, "Open-Meteo")
                if parsed and parsed.get("temperature_c") is not None:
                    return parsed
        except Exception as exc:
            log.warning("Clima %s falló: %s", url, exc)
    return None
