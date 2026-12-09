"""Normalización de importes, fechas y espacios."""
from __future__ import annotations

import re
from datetime import date

IMPORTE_RE = re.compile(r"(?<![\d.,])-?\s?\d{1,3}(?:\.\d{3})*[.,]\d{2}(?!\d)|(?<![\d.,])-?\d+[.,]\d{2}(?!\d)")


def limpiar(texto: str) -> str:
    return re.sub(r"\s+", " ", texto).strip()


def parse_importe(s: str) -> float | None:
    """'1.234,56' -> 1234.56; '0,85-' -> -0.85; '-0.85' -> -0.85."""
    s = s.strip().replace("€", "").replace(" ", "")
    neg = s.startswith("-") or s.endswith("-")
    s = s.strip("-")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "", s.count(".") - 1)
    try:
        v = float(s)
    except ValueError:
        return None
    return round(-v if neg else v, 3)


def importes_en(texto: str) -> list[float]:
    """Todos los importes con dos decimales presentes en un texto."""
    out = []
    for m in IMPORTE_RE.finditer(texto):
        v = parse_importe(m.group(0))
        if v is not None:
            out.append(v)
    return out


FECHA_RE = re.compile(r"(?<!\d)(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4}|\d{2})(?!\d)")
HORA_RE = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::[0-5]\d)?(?!\d)")


def parse_fecha(texto: str) -> date | None:
    m = FECHA_RE.search(texto)
    if not m:
        return None
    d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if y < 100:
        y += 2000
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def parse_hora(texto: str) -> str | None:
    m = HORA_RE.search(texto)
    return f"{int(m.group(1)):02d}:{m.group(2)}" if m else None
