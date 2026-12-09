"""Revisión manual: resaltar cajas de origen y registrar correcciones sin tocar bronze."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import cv2
import numpy as np

from . import bronze as bronze_io
from .config import Config
from .models import Silver
from .preprocess import leer

COLORES = [(0, 0, 255), (255, 0, 0), (0, 160, 0), (0, 140, 255), (200, 0, 200), (160, 160, 0)]


def _campos(s: Silver) -> dict[str, tuple[str, list[int]]]:
    """campo -> (valor extraído, ids de líneas bronze de origen)."""
    c = {
        "tienda": (str(s.tienda), s.tienda_origen),
        "fecha": (str(s.fecha), s.fecha_origen),
        "total": (str(s.total), s.total_origen),
    }
    for i, p in enumerate(s.productos):
        c[f"productos[{i}].nombre"] = (p.nombre, p.origen)
        c[f"productos[{i}].importe"] = (str(p.importe), p.origen)
    return c


def _cargar(cfg: Config, ticket_id: str):
    s = Silver.model_validate_json((cfg.silver / f"{ticket_id}.json").read_text(encoding="utf-8"))
    b = bronze_io.cargar(cfg.bronze / f"{ticket_id}.json")
    return s, b


def _leer_correcciones(cfg: Config) -> dict:
    if cfg.correcciones.exists():
        return json.loads(cfg.correcciones.read_text(encoding="utf-8"))
    return {"revisados": {}, "correcciones": []}


def _guardar_correcciones(cfg: Config, datos: dict) -> None:
    cfg.correcciones.parent.mkdir(parents=True, exist_ok=True)
    cfg.correcciones.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")


def resaltar(cfg: Config, ticket_id: str):
    """Dibuja las cajas de origen de cada dato sobre la imagen y lo marca como revisado."""
    s, b = _cargar(cfg, ticket_id)
    ruta_img = cfg.data_dir / b.imagen
    img = leer(ruta_img if ruta_img.exists() else b.imagen)
    cajas = {l.id: l.box for l in b.lineas}
    campos = _campos(s)
    for n, (campo, (valor, ids)) in enumerate(campos.items()):
        color = COLORES[n % len(COLORES)]
        for i in ids:
            pts = cajas.get(i)
            if pts is None:
                continue
            pts = [[int(x), int(y)] for x, y in pts]
            cv2.polylines(img, [np.array(pts)], True, color, 2)
            cv2.putText(img, f"{campo}", (pts[0][0], max(12, pts[0][1] - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)
    cfg.revision.mkdir(parents=True, exist_ok=True)
    salida = cfg.revision / f"{ticket_id}.png"
    cv2.imencode(".png", img)[1].tofile(str(salida))
    datos = _leer_correcciones(cfg)
    datos["revisados"][ticket_id] = len(campos)
    _guardar_correcciones(cfg, datos)
    return salida, campos


def corregir(cfg: Config, ticket_id: str, campo: str, nuevo: str) -> dict:
    s, _ = _cargar(cfg, ticket_id)
    campos = _campos(s)
    if campo not in campos:
        raise KeyError(f"Campo desconocido: {campo}. Disponibles: {', '.join(campos)}")
    registro = {
        "ticket_id": ticket_id,
        "campo": campo,
        "valor_original": campos[campo][0],
        "valor_corregido": nuevo,
        "fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    datos = _leer_correcciones(cfg)
    datos["correcciones"].append(registro)
    _guardar_correcciones(cfg, datos)
    return registro


def grado_ajuste(cfg: Config) -> tuple[int, int, float | None]:
    """Proporción de campos corregidos sobre los revisados."""
    d = _leer_correcciones(cfg)
    revisados = sum(d["revisados"].values())
    corregidos = len({(c["ticket_id"], c["campo"]) for c in d["correcciones"]})
    return corregidos, revisados, (corregidos / revisados if revisados else None)
