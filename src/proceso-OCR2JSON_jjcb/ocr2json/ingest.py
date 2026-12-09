"""Paso 1: leer imágenes de una carpeta y asignar un ticket_id único y estable."""
from __future__ import annotations

import hashlib
from pathlib import Path

EXTENSIONES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}


def ticket_id_de(path: Path) -> str:
    """Hash del contenido: el mismo fichero siempre produce el mismo id."""
    return "t_" + hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def listar_imagenes(entrada: Path) -> list[tuple[str, Path]]:
    if entrada.is_file():
        rutas = [entrada]
    else:
        rutas = sorted(p for p in entrada.rglob("*") if p.suffix.lower() in EXTENSIONES)
    return [(ticket_id_de(p), p) for p in rutas]
