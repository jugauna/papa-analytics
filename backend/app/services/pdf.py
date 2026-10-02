from __future__ import annotations

import base64
import io
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import httpx
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.config import settings
from app.services.flight import format_art, format_duration, gsd_cm, layer_area_ha, layer_center
from app.services.indices import class_areas, histogram

INK = HexColor("#18181b")
MUTED = HexColor("#52525b")
LINE = HexColor("#d4d4d8")
PANEL = HexColor("#f4f4f5")
ACCENT = HexColor("#0f766e")
FOOT = HexColor("#3f3f46")


def _decode_image(data: str | None) -> io.BytesIO | None:
    if not data:
        return None
    raw = data.split(",", 1)[1] if "," in data else data
    try:
        return io.BytesIO(base64.b64decode(raw))
    except Exception:
        return None


def _fetch_preview(titiler_url: str, file_url: str, extra: str = "") -> io.BytesIO | None:
    if not file_url:
        return None
    extra = extra.replace("bidx=1,2,3", "bidx=1&bidx=2&bidx=3")
    qs = f"url={file_url}&max_size=1400"
    if extra:
        qs = f"{qs}&{extra}"
    url = f"{titiler_url.rstrip('/')}/cog/preview.png?{qs}"
    try:
        with httpx.Client(timeout=60) as client:
            res = client.get(url)
            res.raise_for_status()
            return io.BytesIO(res.content)
    except Exception:
        return None


def _histogram_png(
    cog_path: str | None,
    vmin: float | None = None,
    vmax: float | None = None,
    clip: dict | None = None,
    label: str = "Índice",
) -> io.BytesIO | None:
    if not cog_path or not Path(cog_path).exists():
        return None
    data = histogram(cog_path, vmin=vmin, vmax=vmax, clip=clip)
    fig, ax = plt.subplots(figsize=(4.2, 1.55), dpi=140)
    edges = data["bins"]
    counts = data["counts"]
    widths = [edges[i + 1] - edges[i] for i in range(len(counts))]
    ax.bar(edges[:-1], counts, width=widths, align="edge", color="#0f766e", edgecolor="none")
    ax.set_facecolor("#f4f4f5")
    fig.patch.set_facecolor("#ffffff")
    ax.tick_params(colors="#52525b", labelsize=7)
    for spine in ax.spines.values():
        spine.set_color("#d4d4d8")
    ax.set_xlabel(label, color="#52525b", fontsize=7)
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def _legend_png(vmin: float, vmax: float) -> io.BytesIO:
    fig, ax = plt.subplots(figsize=(4.2, 0.42), dpi=140)
    gradient = [[i / 255 for i in range(256)]]
    ax.imshow(gradient, aspect="auto", cmap="RdYlGn", extent=[vmin, vmax, 0, 1])
    ax.set_yticks([])
    ax.tick_params(colors="#52525b", labelsize=7)
    fig.patch.set_facecolor("#ffffff")
    fig.tight_layout(pad=0.15)
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


def _fmt(value, digits=3) -> str:
    if value is None:
        return "—"
    try:
        return f"{float(value):.{digits}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "—"


def _ha(value) -> str:
    return f"{_fmt(value)} ha"


def _center_text(lat: float | None, lon: float | None) -> str:
    if lat is None or lon is None:
        return "—"
    return f"{lat:.7f}, {lon:.7f} (WGS84)"


def _weather_line(weather: dict | None, sky: str = "") -> str:
    if not weather and not sky:
        return "Sin datos de clima"
    parts = []
    label = sky or (weather or {}).get("label") or ""
    if label:
        parts.append(str(label))
    if weather:
        if weather.get("temperature_c") is not None:
            parts.append(f"{_fmt(weather['temperature_c'], 1)} °C")
        if weather.get("humidity") is not None:
            parts.append(f"Humedad {_fmt(weather['humidity'], 0)}%")
        if weather.get("wind_kmh") is not None:
            parts.append(f"Viento {_fmt(weather['wind_kmh'], 0)} km/h")
        rain = weather.get("precipitation_mm")
        if rain is not None:
            parts.append("Sin lluvia" if float(rain) == 0 else f"Lluvia {_fmt(rain, 1)} mm")
    return " · ".join(parts) if parts else "Sin datos de clima"


def _bands(kind: str, count: int) -> str:
    if kind == "orthomosaic":
        return f"{count} (Rojo, Verde, Azul)"
    labels = {"vari": "VARI", "tgi": "TGI", "ndvi": "NDVI", "ndre": "NDRE"}
    if kind in labels:
        return f"1 ({labels[kind]})"
    if kind == "dsm":
        return "1 (Elevación)"
    return str(count)


def reference_lines(kind: str) -> list[str]:
    if kind == "ndvi":
        return [
            "Referencia NDVI, no es el corte de las zonas.",
            "-1 a 0: agua, nubes, sombras fuertes.",
            "0 a 0,15: suelo desnudo, caminos, rastrojo.",
            "0,15 a 0,3: vegetación rala o recién emergida.",
            "0,3 a 0,5: vegetación moderada o con estrés.",
            "0,5 a 0,7: cultivo en buen estado, sin cerrar.",
            "0,7 a 0,9: cultivo denso y sano.",
            "En emergencia un lote bueno da 0,2-0,4. Con el surco cerrado, 0,8-0,9.",
            "Al final del ciclo el NDVI baja porque la planta se seca.",
            "Menos de 0,2 suele ser suelo. El corte de este lote es relativo.",
        ]
    if kind == "vari":
        return [
            "Referencia VARI, no es una escala fija.",
            "Suelo: por debajo de 0,02.",
            "Débil, media y vigorosa: tercios de la vegetación de este lote.",
            "Barbecho: suelo y maleza. Pastizal: suelo, cubierta rala y densa.",
            "Papa: suelo, emergencia y lomos. No separa maleza de papa.",
            "El VARI no se lee con la tabla de NDVI.",
        ]
    if kind == "ndre":
        return [
            "El NDRE no usa la tabla de NDVI.",
            "El suelo es el cuarto más bajo de este lote. El resto son tercios.",
            "En cultivo sano suele estar entre 0,2 y 0,6.",
        ]
    if kind == "tgi":
        return [
            "El TGI no usa la tabla de NDVI.",
            "El suelo es el cuarto más bajo de este lote. El resto son tercios.",
        ]
    return []


@dataclass
class LayerPage:
    title: str
    kind: str
    image: io.BytesIO | None
    area_ha: float
    center: tuple[float | None, float | None]
    gsd: float | None
    bands: str
    stats: dict = field(default_factory=dict)
    classes: list[dict] = field(default_factory=list)
    vmin: float | None = None
    vmax: float | None = None
    hist: io.BytesIO | None = None
    legend: io.BytesIO | None = None


@dataclass
class CultivoReport:
    """Dosis con su costo, curva del lote y puntos de muestreo. Cada parte es opcional."""

    dose_rows: list[dict] = field(default_factory=list)
    product: str = ""
    unit: str = "kg"
    price: float | None = None
    dose_total: float = 0
    cost: float | None = None
    cost_ha: float | None = None
    curve: io.BytesIO | None = None
    samples: list[dict] = field(default_factory=list)

    @property
    def has_page(self) -> bool:
        return bool(self.dose_rows or self.curve)


@dataclass
class ReportMeta:
    project_name: str
    notes: str
    acquired: str
    duration: str
    weather_line: str
    exported: str
    org: str
    contact: str
    layers: list[LayerPage]
    zones: list[dict]
    zone_image: io.BytesIO | None
    total_zone_ha: float
    reference: list[str] = field(default_factory=list)
    cultivo: CultivoReport | None = None


def _money(value: float | None) -> str:
    if value is None:
        return "—"
    return "$ " + f"{value:,.0f}".replace(",", ".")


def curve_png(flights: list[dict]) -> io.BytesIO | None:
    """Un gráfico por medida, una sola escala cada uno. None si ninguna tiene dos fechas."""
    index = lambda v: f"{v:.2f}".replace(".", ",").replace("-", "−")  # noqa: E731
    # Canopia siempre de 0 a 100. Un índice, con un rango mínimo de 0,1 para no agrandar ruido.
    metrics = [
        ("canopy_pct", "Canopia (%)", lambda v: f"{v:.0f} %", (0.0, 100.0)),
        ("ndvi_mean", "NDVI medio del lote", index, 0.1),
        ("vari_mean", "VARI medio del lote", index, 0.1),
    ]
    series = []
    for key, title, fmt, scale in metrics:
        points = sorted(
            (f["flight_started_at"], f[key])
            for f in flights
            if f.get("flight_started_at") and f.get(key) is not None
        )
        if len(points) >= 2:
            series.append((title, fmt, scale, points))
    if not series:
        return None
    from matplotlib.dates import DateFormatter
    from matplotlib.ticker import FuncFormatter, MaxNLocator

    fig, axes = plt.subplots(len(series), 1, figsize=(6.8, 1.55 * len(series)), dpi=140, squeeze=False)
    for ax, (title, fmt, scale, points) in zip(axes[:, 0], series):
        xs = [when for when, _ in points]
        ys = [value for _, value in points]
        ax.plot(xs, ys, color="#0f766e", linewidth=1.6, marker="o", markersize=4.5,
                markeredgecolor="white", markeredgewidth=1.2)
        ax.annotate(fmt(ys[-1]), (xs[-1], ys[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=7, color="#18181b")
        ax.set_title(title, loc="left", fontsize=8, color="#18181b")
        ax.xaxis.set_major_formatter(DateFormatter("%d/%m"))
        ax.tick_params(colors="#52525b", labelsize=7)
        ax.grid(axis="y", color="#e4e4e7", linewidth=0.6)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color("#d4d4d8")
        ax.margins(x=0.08)
        if isinstance(scale, tuple):
            ax.set_ylim(*scale)
        else:
            lo, hi = min(ys), max(ys)
            half = max((hi - lo) * 0.6, scale / 2)
            mid = (hi + lo) / 2
            ax.set_ylim(mid - half, mid + half)
        ax.yaxis.set_major_locator(MaxNLocator(4))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "−")))
    fig.tight_layout()
    buf = io.BytesIO()
    fig.savefig(buf, format="png")
    plt.close(fig)
    buf.seek(0)
    return buf


class _Doc:
    def __init__(self, dest: Path, meta: ReportMeta):
        self.meta = meta
        self.c = canvas.Canvas(str(dest), pagesize=A4)
        self.W, self.H = A4
        self.page = 0
        self.total = 0

    def new_page(self) -> None:
        if self.page:
            self.c.showPage()
        self.page += 1
        self._chrome()

    def _chrome(self) -> None:
        c = self.c
        c.setFillColor(INK)
        c.setFont("Helvetica", 9)
        c.drawString(14 * mm, self.H - 10 * mm, str(self.page))
        c.setStrokeColor(LINE)
        c.setLineWidth(0.4)
        c.line(14 * mm, 16 * mm, self.W - 14 * mm, 16 * mm)
        c.setFillColor(FOOT)
        c.setFont("Helvetica-Bold", 8)
        c.drawString(14 * mm, 11 * mm, self.meta.org)
        c.setFont("Helvetica", 7)
        if self.meta.contact:
            c.drawString(14 * mm, 7.5 * mm, self.meta.contact)
        right = f"Creado en Papa Analytics el {self.meta.exported}, {self.meta.project_name}"
        c.drawRightString(self.W - 14 * mm, 9 * mm, right)

    def cover(self) -> None:
        self.new_page()
        c = self.c
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 22)
        c.drawString(14 * mm, self.H - 28 * mm, self.meta.project_name)
        c.setFont("Helvetica", 9)
        c.setFillColor(MUTED)
        c.drawString(14 * mm, self.H - 35 * mm, "Informe de lote")
        y = self.H - 48 * mm
        box = [
            ("Fecha de adquisición", self.meta.acquired),
            ("Duración del vuelo", self.meta.duration),
            ("Clima del día", self.meta.weather_line),
        ]
        for label, value in box:
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 8)
            c.drawString(14 * mm, y, label)
            c.setFillColor(INK)
            c.setFont("Helvetica", 10)
            c.drawString(14 * mm, y - 12, value)
            y -= 22 * mm

        if self.meta.notes:
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 8)
            c.drawString(14 * mm, y, "Notas")
            y -= 6 * mm
            c.setFillColor(INK)
            c.setFont("Helvetica", 9)
            for line in self._wrap(self.meta.notes, 95)[:6]:
                c.drawString(14 * mm, y, line)
                y -= 12

        y -= 8 * mm
        headers = ["Nombre de la capa", "Fecha de adquisición", "Centro", "Área", "Página"]
        rows = []
        page_no = 2
        for layer in self.meta.layers:
            lat, lon = layer.center
            rows.append(
                [
                    layer.title,
                    self.meta.acquired,
                    _center_text(lat, lon),
                    _ha(layer.area_ha),
                    str(page_no),
                ]
            )
            page_no += 1
        if self.meta.zones:
            rows.append(
                [
                    "Anotaciones",
                    self.meta.acquired,
                    "—",
                    _ha(self.meta.total_zone_ha),
                    str(page_no),
                ]
            )
            page_no += 1
        if self.meta.reference:
            rows.append(
                [
                    "Referencia",
                    self.meta.acquired,
                    "—",
                    "—",
                    str(page_no),
                ]
            )
        self._table(14 * mm, y, self.W - 28 * mm, headers, rows, [42 * mm, 38 * mm, 58 * mm, 28 * mm, 16 * mm])

    def layer_page(self, layer: LayerPage) -> None:
        self.new_page()
        c = self.c
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(14 * mm, self.H - 22 * mm, layer.title)
        c.setFont("Helvetica", 8)
        c.setFillColor(MUTED)
        c.drawString(14 * mm, self.H - 28 * mm, "Índice" if layer.kind in {"vari", "tgi", "ndvi", "ndre"} else "Ortomosaico")

        map_w, map_h = 118 * mm, 138 * mm if layer.classes else 150 * mm
        map_y = 40 * mm if layer.classes else 28 * mm
        self._image(layer.image, 14 * mm, map_y, map_w, map_h)
        x = 136 * mm
        y = self.H - 38 * mm
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 10)
        c.drawString(x, y, "Detalles de la capa")
        y -= 8 * mm
        lat, lon = layer.center
        details = [
            ("Fecha de adquisición", self.meta.acquired),
            ("Duración", self.meta.duration),
            ("Centro", _center_text(lat, lon)),
            ("Área", f"~{_ha(layer.area_ha)}"),
            ("GSD", f"{_fmt(layer.gsd, 3)} cm/px" if layer.gsd is not None else "—"),
            ("Bandas", layer.bands),
            ("Clima", self.meta.weather_line),
        ]
        for label, value in details:
            c.setFillColor(MUTED)
            c.setFont("Helvetica", 7)
            c.drawString(x, y, label)
            y -= 10
            c.setFillColor(INK)
            c.setFont("Helvetica", 8)
            for line in self._wrap(str(value), 34):
                c.drawString(x, y, line)
                y -= 11
            y -= 3

        if layer.kind in {"vari", "tgi", "ndvi", "ndre"}:
            y -= 2 * mm
            c.setFillColor(INK)
            c.setFont("Helvetica-Bold", 10)
            c.drawString(x, y, "Histograma y leyenda")
            y -= 38 * mm
            if layer.hist:
                self._image(layer.hist, x, y, 60 * mm, 34 * mm)
            y -= 10 * mm
            if layer.legend:
                self._image(layer.legend, x, y, 60 * mm, 8 * mm)
            y -= 10 * mm
            c.setFont("Helvetica-Bold", 9)
            c.setFillColor(INK)
            c.drawString(x, y, "Opciones de visualización")
            y -= 12
            opts = [
                ("Histograma de ecualización", "Desactivado"),
                ("Valor mínimo seleccionado", _fmt(layer.vmin)),
                ("Valor máximo seleccionado", _fmt(layer.vmax)),
                ("Valores fuera de rango", "Transparente"),
            ]
            for label, value in opts:
                c.setFont("Helvetica", 7)
                c.setFillColor(MUTED)
                c.drawString(x, y, label)
                c.setFillColor(INK)
                c.drawRightString(self.W - 14 * mm, y, value)
                y -= 11
            y -= 4
            c.setFont("Helvetica-Bold", 9)
            c.drawString(x, y, "Estadísticas")
            y -= 12
            stats = layer.stats
            rows = [
                ("Área de capas", _ha(layer.area_ha)),
                ("Índice medio", _fmt(stats.get("mean"), 5)),
                ("SD del índice", _fmt(stats.get("std"), 5)),
                ("Media del índice (visible)", _fmt(stats.get("visible_mean"), 5)),
                ("SD del índice (visible)", _fmt(stats.get("visible_std"), 5)),
            ]
            for label, value in rows:
                c.setFont("Helvetica", 7)
                c.setFillColor(MUTED)
                c.drawString(x, y, label)
                c.setFillColor(INK)
                c.drawRightString(self.W - 14 * mm, y, value)
                y -= 11

            if layer.classes:
                y = 36 * mm
                c.setFillColor(INK)
                c.setFont("Helvetica", 8)
                for item in layer.classes:
                    line = f"{item['name']}: {_ha(item['area_ha'])} → {_fmt(item['pct'], 2)} %"
                    c.drawString(14 * mm, y, line)
                    y -= 11

    def annotations(self) -> None:
        if not self.meta.zones:
            return
        self.new_page()
        c = self.c
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(14 * mm, self.H - 22 * mm, "Ortomosaico — LOTE")
        c.setFont("Helvetica", 8)
        c.setFillColor(MUTED)
        c.drawString(14 * mm, self.H - 28 * mm, f"con {len(self.meta.zones)} anotaciones")
        if self.meta.zone_image:
            self._image(self.meta.zone_image, 14 * mm, 92 * mm, 182 * mm, 155 * mm)
        headers = ["Nombre", "Tipo", "Área", "Color"]
        rows = [
            [z.get("name") or "ÁREA", z.get("tipo") or "Área", _ha(z.get("area_ha")), z.get("color") or "—"]
            for z in self.meta.zones
        ]
        rows.append(["Superficie del lote", "", _ha(self.meta.total_zone_ha), ""])
        self._table(
            14 * mm,
            86 * mm,
            182 * mm,
            headers,
            rows,
            [70 * mm, 28 * mm, 42 * mm, 42 * mm],
        )

    def cultivo_page(self) -> None:
        crop = self.meta.cultivo
        if not crop or not crop.has_page:
            return
        self.new_page()
        c = self.c
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(14 * mm, self.H - 22 * mm, "Cultivo")
        y = self.H - 30 * mm
        if crop.dose_rows:
            unit = crop.unit or "kg"
            c.setFont("Helvetica", 9)
            c.setFillColor(MUTED)
            line = f"Producto: {crop.product or 'sin nombre'} · dosis en {unit}/ha"
            if crop.price is not None:
                line += f" · precio {_money(crop.price)} por {unit}"
            c.drawString(14 * mm, y, line)
            headers = ["Zona", "Área", f"Dosis ({unit}/ha)", f"Total ({unit})", "Costo"]
            rows = [
                [
                    r["name"],
                    _ha(r["area_ha"]),
                    _fmt(r["dose"], 1),
                    _fmt(r["total"], 1),
                    _money(r["cost"]),
                ]
                for r in crop.dose_rows
            ]
            rows.append(["Total", "", "", _fmt(crop.dose_total, 1), _money(crop.cost)])
            self._table(14 * mm, y - 4 * mm, 182 * mm, headers, rows, [58 * mm, 30 * mm, 32 * mm, 32 * mm, 30 * mm])
            y -= 4 * mm + 8 * mm * (len(rows) + 1)
            if crop.cost_ha is not None:
                c.setFillColor(INK)
                c.setFont("Helvetica-Bold", 9)
                c.drawString(14 * mm, y - 6 * mm, f"Costo por hectárea: {_money(crop.cost_ha)}")
                y -= 6 * mm
            y -= 10 * mm
        if crop.curve:
            c.setFillColor(INK)
            c.setFont("Helvetica-Bold", 11)
            c.drawString(14 * mm, y, "Curva del lote")
            c.setFont("Helvetica", 8)
            c.setFillColor(MUTED)
            c.drawString(14 * mm, y - 5 * mm, "Promedio dentro del lote efectivo de cada vuelo, suelo incluido.")
            height = min(y - 5 * mm - 24 * mm, 120 * mm)
            self._image(crop.curve, 14 * mm, y - 8 * mm - height, 182 * mm, height)

    def samples_pages(self) -> None:
        crop = self.meta.cultivo
        if not crop or not crop.samples:
            return
        per_page = 28
        for start in range(0, len(crop.samples), per_page):
            self.new_page()
            c = self.c
            c.setFillColor(INK)
            c.setFont("Helvetica-Bold", 16)
            c.drawString(14 * mm, self.H - 22 * mm, "Puntos de muestreo")
            c.setFont("Helvetica", 8)
            c.setFillColor(MUTED)
            c.drawString(
                14 * mm,
                self.H - 28 * mm,
                "Dentro de cada zona y del lote efectivo, fuera de la cabecera. Coordenadas WGS84.",
            )
            rows = [
                [p["name"], p["zone"], f"{p['lat']:.6f}", f"{p['lon']:.6f}"]
                for p in crop.samples[start : start + per_page]
            ]
            self._table(
                14 * mm, self.H - 34 * mm, 182 * mm, ["Punto", "Zona", "Latitud", "Longitud"], rows,
                [50 * mm, 52 * mm, 40 * mm, 40 * mm],
            )

    def reference_page(self) -> None:
        if not self.meta.reference:
            return
        self.new_page()
        c = self.c
        c.setFillColor(INK)
        c.setFont("Helvetica-Bold", 16)
        c.drawString(14 * mm, self.H - 22 * mm, "Referencia, no es una regla")
        c.setFillColor(MUTED)
        c.setFont("Helvetica", 9)
        c.drawString(14 * mm, self.H - 30 * mm, "Sirve para leer el índice. No define el corte de las zonas.")
        y = self.H - 42 * mm
        c.setFillColor(INK)
        c.setFont("Helvetica", 10)
        for line in self.meta.reference:
            for wrapped in self._wrap(line, 92):
                c.drawString(14 * mm, y, wrapped)
                y -= 14

    def _image(self, buf: io.BytesIO | None, x, y, w, h) -> None:
        if not buf:
            self.c.setStrokeColor(LINE)
            self.c.setFillColor(PANEL)
            self.c.rect(x, y, w, h, fill=1, stroke=1)
            self.c.setFillColor(MUTED)
            self.c.setFont("Helvetica", 8)
            self.c.drawCentredString(x + w / 2, y + h / 2, "Sin vista previa")
            return
        buf.seek(0)
        self.c.drawImage(ImageReader(buf), x, y, width=w, height=h, preserveAspectRatio=True, anchor="c", mask="auto")

    def _table(self, x, y, width, headers, rows, col_w) -> None:
        c = self.c
        row_h = 8 * mm
        header_h = 8 * mm
        top = y
        c.setFillColor(INK)
        c.rect(x, top - header_h, width, header_h, fill=1, stroke=0)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 7)
        cx = x
        for i, head in enumerate(headers):
            c.drawString(cx + 2 * mm, top - header_h + 3 * mm, head)
            cx += col_w[i]
        yy = top - header_h
        for r, row in enumerate(rows):
            yy -= row_h
            c.setFillColor(HexColor("#fafafa") if r % 2 == 0 else white)
            c.rect(x, yy, width, row_h, fill=1, stroke=0)
            c.setStrokeColor(LINE)
            c.setLineWidth(0.3)
            c.rect(x, yy, width, row_h, fill=0, stroke=1)
            c.setFillColor(INK)
            c.setFont("Helvetica", 7)
            cx = x
            for i, cell in enumerate(row):
                c.drawString(cx + 2 * mm, yy + 3 * mm, str(cell)[:42])
                cx += col_w[i]
        c.setStrokeColor(LINE)
        c.rect(x, top - header_h, width, header_h, fill=0, stroke=1)

    def _wrap(self, text: str, width: int) -> list[str]:
        words = (text or "").replace("\n", " ").split()
        lines, current = [], ""
        for word in words:
            trial = f"{current} {word}".strip()
            if len(trial) <= width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines or [""]


def build_report(
    dest: Path,
    *,
    project_name: str,
    notes: str,
    total_ha: float,
    zones: list[dict],
    rgb_image: str | None,
    vari_image: str | None,
    rgb_preview: io.BytesIO | None,
    vari_preview: io.BytesIO | None,
    vari_cog: str | None,
    acquired: str = "",
    duration: str = "",
    weather_line: str = "",
    layers: list[LayerPage] | None = None,
    zone_image: io.BytesIO | None = None,
    index_kind: str = "",
    cultivo: CultivoReport | None = None,
) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    meta = ReportMeta(
        project_name=project_name,
        notes=notes,
        acquired=acquired or now,
        duration=duration or "—",
        weather_line=weather_line or "Sin datos de clima",
        exported=now,
        org=settings.report_org,
        contact=settings.report_contact,
        layers=layers or [],
        zones=zones,
        zone_image=zone_image or _decode_image(rgb_image) or _decode_image(vari_image),
        total_zone_ha=total_ha,
        reference=reference_lines(index_kind),
        cultivo=cultivo,
    )
    label = {"vari": "VARI", "tgi": "TGI", "ndvi": "NDVI", "ndre": "NDRE"}.get(index_kind, "Índice")
    if not meta.layers:
        if rgb_preview or rgb_image:
            meta.layers.append(
                LayerPage(
                    title="Ortomosaico",
                    kind="orthomosaic",
                    image=_decode_image(rgb_image) or rgb_preview,
                    area_ha=total_ha,
                    center=(None, None),
                    gsd=None,
                    bands="3 (Rojo, Verde, Azul)",
                )
            )
        if vari_preview or vari_image or vari_cog:
            vmin = vmax = None
            stats = histogram(vari_cog) if vari_cog else {}
            meta.layers.append(
                LayerPage(
                    title=label,
                    kind=index_kind or "vari",
                    image=_decode_image(vari_image) or vari_preview,
                    area_ha=total_ha,
                    center=(None, None),
                    gsd=gsd_cm(vari_cog),
                    bands=_bands(index_kind or "vari", 1),
                    stats=stats,
                    vmin=stats.get("min") if stats else vmin,
                    vmax=stats.get("max") if stats else vmax,
                    hist=_histogram_png(vari_cog, label=label),
                    legend=_legend_png(stats.get("min", -0.4), stats.get("max", 0.4)) if stats else None,
                )
            )
    doc = _Doc(dest, meta)
    doc.total = 1 + len(meta.layers) + (1 if meta.zones else 0) + (1 if meta.reference else 0)
    doc.cover()
    for layer in meta.layers:
        doc.layer_page(layer)
    doc.annotations()
    doc.cultivo_page()
    doc.samples_pages()
    doc.reference_page()
    doc.c.save()
    return dest


def build_layer_pages(
    *,
    rgb,
    vari,
    dsm,
    index_kind: str = "vari",
    include_rgb: bool,
    include_vari: bool,
    include_dsm: bool,
    rgb_preview: io.BytesIO | None,
    vari_preview: io.BytesIO | None,
    dsm_preview: io.BytesIO | None,
    zone_ha: float,
    vari_min: float | None,
    vari_max: float | None,
    clip: dict | None = None,
    class_zones: list | None = None,
) -> list[LayerPage]:
    pages: list[LayerPage] = []
    label = {"vari": "VARI", "tgi": "TGI", "ndvi": "NDVI", "ndre": "NDRE"}.get(index_kind, "Índice")
    if include_vari and vari:
        vmin = vari_min if vari_min is not None else vari.value_min
        vmax = vari_max if vari_max is not None else vari.value_max
        stats = histogram(vari.cog_path, vmin=vmin, vmax=vmax, clip=clip)
        lat, lon = layer_center(vari)
        area = zone_ha or layer_area_ha(vari)
        if class_zones:
            total = sum(z.area_ha for z in class_zones) or 1
            classes = [
                {
                    "name": f"{z.name} · {z.description}" if z.description else z.name,
                    "area_ha": z.area_ha,
                    "pct": z.area_ha / total * 100,
                }
                for z in class_zones
            ]
        else:
            mid = (vmin + vmax) / 2
            classes = class_areas(
                vari.cog_path,
                [
                    (f"{label} bajo ({_fmt(vmin)} – {_fmt(mid)})", vmin, mid),
                    (f"{label} medio ({_fmt(mid)} – {_fmt((mid + vmax) / 2)})", mid, (mid + vmax) / 2),
                    (f"{label} alto ({_fmt((mid + vmax) / 2)} – {_fmt(vmax)})", (mid + vmax) / 2, vmax + 1e-6),
                ],
                clip=clip,
            )
        pages.append(
            LayerPage(
                title=label,
                kind=index_kind or vari.kind,
                image=vari_preview,
                area_ha=area,
                center=(lat, lon),
                gsd=gsd_cm(vari.cog_path),
                bands=_bands(index_kind or vari.kind, vari.band_count),
                stats=stats,
                classes=classes,
                vmin=vmin,
                vmax=vmax,
                hist=_histogram_png(vari.cog_path, vmin, vmax, clip, label),
                legend=_legend_png(vmin, vmax),
            )
        )
    if include_rgb and rgb:
        lat, lon = layer_center(rgb)
        pages.append(
            LayerPage(
                title="Ortomosaico",
                kind="orthomosaic",
                image=rgb_preview,
                area_ha=zone_ha or layer_area_ha(rgb),
                center=(lat, lon),
                gsd=gsd_cm(rgb.cog_path),
                bands=_bands("orthomosaic", rgb.band_count),
            )
        )
    if include_dsm and dsm:
        lat, lon = layer_center(dsm)
        pages.append(
            LayerPage(
                title="Modelo de superficie",
                kind="dsm",
                image=dsm_preview,
                area_ha=zone_ha or layer_area_ha(dsm),
                center=(lat, lon),
                gsd=gsd_cm(dsm.cog_path),
                bands=_bands("dsm", dsm.band_count),
            )
        )
    return pages
