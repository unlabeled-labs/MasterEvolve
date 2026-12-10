"""Validación de dependencias para la ejecución 100% local."""
from __future__ import annotations

import importlib
import sys
from dataclasses import dataclass
from pathlib import Path

from . import llm
from .config import Config


@dataclass
class Check:
    nombre: str
    ok: bool
    detalle: str
    critico: bool = True


MODULOS = [("cv2", "opencv-python-headless"), ("numpy", "numpy"), ("onnxruntime", "onnxruntime"),
           ("rapidocr", "rapidocr"), ("pydantic", "pydantic"), ("httpx", "httpx")]


def comprobar(cfg: Config, con_llm: bool = True, entrada: Path | None = None) -> list[Check]:
    checks: list[Check] = []
    v = sys.version_info
    checks.append(Check("Python >= 3.10", v >= (3, 10), f"{v.major}.{v.minor}.{v.micro}"))

    for mod, paquete in MODULOS:
        try:
            m = importlib.import_module(mod)
            checks.append(Check(f"Librería {paquete}", True, getattr(m, "__version__", "ok")))
        except ImportError:
            checks.append(Check(f"Librería {paquete}", False, f"falta; instala con: pip install {paquete}"))

    ocr_ok = all(c.ok for c in checks if c.nombre.startswith("Librería"))
    if ocr_ok:
        try:
            from .ocr import precargar

            for m in cfg.ocr_modelos:
                precargar(m, cfg.ocr_lang)
            checks.append(Check("Modelos OCR (RapidOCR)", True, f"cargados: {', '.join(cfg.ocr_modelos)}"))
        except Exception as e:  # modelos sin descargar, sin red, etc.
            checks.append(Check("Modelos OCR (RapidOCR)", False, f"no se pudieron cargar: {e}"))

    if con_llm:
        ok, detalle = llm.disponible(cfg)
        checks.append(Check(f"LLM {cfg.llm_model} ({cfg.llm_provider})", ok, detalle, critico=False))

    for nombre, ruta in (("Carpeta de entrada", entrada or cfg.raw),):
        checks.append(Check(nombre, ruta.exists(), str(ruta) + ("" if ruta.exists() else " (créala y añade imágenes)")))
    return checks


def informe(checks: list[Check]) -> bool:
    """Imprime el estado y devuelve True si no falla ningún requisito crítico."""
    for c in checks:
        marca = "OK " if c.ok else ("AVISO" if not c.critico else "FALLO")
        print(f"[{marca}] {c.nombre}: {c.detalle}")
    return all(c.ok or not c.critico for c in checks)
