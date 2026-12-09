"""Paso 4: guardar la salida del OCR sin modificarla."""
from __future__ import annotations

from pathlib import Path

from .models import Bronze


def guardar(bronze: Bronze, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{bronze.ticket_id}.json"
    ruta.write_text(bronze.model_dump_json(indent=2), encoding="utf-8")
    return ruta


def cargar(ruta: Path) -> Bronze:
    return Bronze.model_validate_json(ruta.read_text(encoding="utf-8"))
