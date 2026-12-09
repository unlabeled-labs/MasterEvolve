"""Paso 2 (OpenCV): recortar, enderezar y ajustar contraste.

Se conserva la imagen original; la procesada se guarda aparte y es la que
referencia bronze (las cajas del OCR están en sus coordenadas).
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

MAX_LADO = 2200


def leer(path: Path) -> np.ndarray:
    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError(f"No se pudo leer la imagen: {path}")
    return img


def _orden_puntos(pts: np.ndarray) -> np.ndarray:
    s, d = pts.sum(axis=1), np.diff(pts, axis=1).ravel()
    return np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], dtype="float32")


def _recortar_documento(img: np.ndarray) -> np.ndarray | None:
    """Busca el contorno cuadrilátero del papel y corrige la perspectiva."""
    gris = cv2.GaussianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), (7, 7), 0)
    _, mask = cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((15, 15), np.uint8))
    cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not cnts:
        return None
    c = max(cnts, key=cv2.contourArea)
    if cv2.contourArea(c) < 0.25 * img.shape[0] * img.shape[1]:
        return None
    approx = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
    if len(approx) != 4:
        return None
    tl, tr, br, bl = _orden_puntos(approx.reshape(4, 2).astype("float32"))
    ancho = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    alto = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if ancho < 100 or alto < 100:
        return None
    dst = np.array([[0, 0], [ancho - 1, 0], [ancho - 1, alto - 1], [0, alto - 1]], dtype="float32")
    M = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl], dtype="float32"), dst)
    return cv2.warpPerspective(img, M, (ancho, alto), borderValue=(255, 255, 255))


def _enderezar(img: np.ndarray) -> np.ndarray:
    """Corrige pequeñas inclinaciones (±15°) con el ángulo del texto oscuro."""
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    bn = cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]
    ys, xs = np.where(bn > 0)
    if len(xs) < 500:
        return img
    ang = cv2.minAreaRect(np.column_stack([xs, ys]).astype("float32"))[-1]
    ang = ang - 90 if ang > 45 else ang
    if abs(ang) < 0.5 or abs(ang) > 15:
        return img
    h, w = img.shape[:2]
    M = cv2.getRotationMatrix2D((w / 2, h / 2), ang, 1.0)
    return cv2.warpAffine(img, M, (w, h), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))


def _contraste(img: np.ndarray) -> np.ndarray:
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(l)
    return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)


def preparar(origen: Path, destino: Path) -> Path:
    img = leer(origen)
    h, w = img.shape[:2]
    if max(h, w) > MAX_LADO:
        f = MAX_LADO / max(h, w)
        img = cv2.resize(img, (int(w * f), int(h * f)), interpolation=cv2.INTER_AREA)
    recorte = _recortar_documento(img)
    img = img if recorte is None else recorte
    img = _contraste(_enderezar(img))
    destino.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".png", img)[1].tofile(str(destino))
    return destino
