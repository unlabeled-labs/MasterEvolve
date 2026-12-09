"""Paso 3: OCR con RapidOCR (PP-OCR sobre ONNX Runtime) y consenso entre varios reconocedores.

Un detector (el del primer modelo) localiza las cajas; cada recorte lo leen varios reconocedores y se
elige el texto por voto ponderado por puntuación. El PP-OCRv6 es multilingüe (puede confundir una
"B" con un ideograma), los PP-OCRv5 `latin`/`en` solo conocen caracteres latinos y cometen otros errores.
Bronze conserva la lectura de cada modelo en `candidatos`.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path

import cv2
import numpy as np

from .models import Candidato, Linea
from .preprocess import leer

_engines: dict[str, object] = {}

MODELOS_CONOCIDOS = ("v6", "v5latin", "v5en")


def _params(nombre: str, lang: str) -> dict:
    from rapidocr import LangRec, OCRVersion
    from rapidocr import ModelType as M

    base = {"Global.log_level": "error"}
    if nombre == "v6":
        return {**base, "Rec.lang_type": lang}
    v5 = {"Rec.ocr_version": OCRVersion.PPOCRV5, "Rec.model_type": M.MOBILE}
    if nombre == "v5latin":
        return {**base, **v5, "Rec.lang_type": LangRec.LATIN}
    if nombre == "v5en":
        return {**base, **v5, "Rec.lang_type": LangRec.EN}
    raise ValueError(f"Modelo OCR desconocido: {nombre} (disponibles: {', '.join(MODELOS_CONOCIDOS)})")


def get_engine(nombre: str, lang: str = "es"):
    if nombre not in _engines:
        from rapidocr import RapidOCR

        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        _engines[nombre] = RapidOCR(params=_params(nombre, lang))
    return _engines[nombre]


def precargar(nombre: str, lang: str = "es") -> None:
    """Fuerza la descarga y carga real de detector y reconocedor (RapidOCR los carga de forma perezosa,
    solo cuando detecta texto; una imagen en blanco no basta)."""
    img = np.full((64, 360, 3), 255, np.uint8)
    cv2.putText(img, "TOTAL 12,50 A", (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 0), 2)
    e = get_engine(nombre, lang)
    e(img, use_det=True, use_cls=True, use_rec=True)  # detector (+ reconocedor si detecta texto)
    e(img, use_det=False, use_cls=False, use_rec=True)  # reconocedor, siempre


# ---------- Consenso ----------
def _clave(t: str) -> str:
    """Forma comparable: sin acentos, espacios ni mayúsculas, con ',' = '.'."""
    t = unicodedata.normalize("NFD", t.lower().replace(",", "."))
    return re.sub(r"[\s̀-ͯ]", "", t)


def _solo_latino(t: str) -> bool:
    return all(ord(c) < 0x250 or c in "€–—·«»" for c in t)


def elegir(cands: list[Candidato]) -> Candidato:
    """Voto ponderado: agrupa lecturas equivalentes y suma sus puntuaciones.

    Una lectura con caracteres no latinos (p. ej. '日' por 'B') pesa una décima. Dentro del grupo
    ganador se prefiere la lectura del primer modelo (conserva los espacios); si no está, la de mayor nota.
    """
    grupos: dict[str, list[Candidato]] = {}
    for c in cands:
        grupos.setdefault(_clave(c.texto), []).append(c)

    def peso(g: list[Candidato]) -> float:
        return sum(c.score * (1.0 if _solo_latino(c.texto) else 0.1) for c in g)

    mejor = max(grupos.values(), key=peso)  # en empate gana el primero (orden de modelos)
    primero = cands[0]
    if primero in mejor and _solo_latino(primero.texto):
        return primero
    return max((c for c in mejor if _solo_latino(c.texto)), key=lambda c: c.score, default=mejor[0])


# ---------- Reconocimiento ----------
def _recorte(img: np.ndarray, box) -> np.ndarray:
    pts = np.array(box, dtype="float32")
    w = int(max(np.linalg.norm(pts[0] - pts[1]), np.linalg.norm(pts[2] - pts[3])))
    h = int(max(np.linalg.norm(pts[0] - pts[3]), np.linalg.norm(pts[1] - pts[2])))
    w, h = max(w, 1), max(h, 1)
    dst = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype="float32")
    c = cv2.warpPerspective(img, cv2.getPerspectiveTransform(pts, dst), (w, h), borderMode=cv2.BORDER_REPLICATE)
    return np.rot90(c) if h * 1.5 > w else c


def reconocer(imagen: Path, lang: str = "es", modelos: tuple[str, ...] = ("v6",)) -> list[Linea]:
    img = leer(imagen)
    primario = get_engine(modelos[0], lang)
    # Flags explícitos: RapidOCR conserva entre llamadas el use_det/use_rec de la última invocación
    res = primario(img, use_det=True, use_cls=True, use_rec=True)
    if res.txts is None:
        return []
    lineas = []
    for i, (box, txt, score) in enumerate(zip(res.boxes, res.txts, res.scores)):
        cands = [Candidato(modelo=modelos[0], texto=str(txt), score=max(0.0, min(1.0, float(score))))]
        if len(modelos) > 1:
            recorte = _recorte(img, box)
            for m in modelos[1:]:
                r = get_engine(m, lang)(recorte, use_det=False, use_cls=False, use_rec=True)
                if r.txts:
                    cands.append(Candidato(modelo=m, texto=str(r.txts[0]), score=max(0.0, min(1.0, float(r.scores[0])))))
        ganador = elegir(cands) if len(cands) > 1 else cands[0]
        lineas.append(
            Linea(
                id=i,
                texto=ganador.texto,
                box=[[float(x), float(y)] for x, y in box],
                score=ganador.score,
                candidatos=cands if len(cands) > 1 else [],
            )
        )
    return lineas
