"""Pasos 6-7: validación con código, cálculo de la nota y marca de revisión.

La nota la calcula este módulo a partir de señales comprobables; nunca la asigna el LLM.
"""
from __future__ import annotations

from pydantic import ValidationError

from .config import Config
from .models import Linea, Producto, Silver
from .normalize import importes_en
from .structure import Extraccion


def _igual(a: float, b: float, tol: float, estricto: bool) -> bool:
    d = round(abs(a - b), 2)
    return d < tol if estricto else d <= tol


def cuadra(ex: Extraccion, cfg: Config) -> bool:
    """La suma de importes (descuentos negativos incluidos) coincide con el total impreso."""
    if ex.total is None or not ex.productos:
        return False
    return _igual(sum(p.importe for p in ex.productos), ex.total, cfg.tolerancia, estricto=True)


def _cantidad_precio_ok(p: Producto, cfg: Config) -> bool:
    if p.cantidad is None or p.precio_unitario is None or p.tipo == "descuento":
        return True
    return _igual(p.cantidad * p.precio_unitario, p.importe, cfg.tolerancia, estricto=False)


def evaluar(ticket_id: str, ex: Extraccion, lineas: list[Linea], cfg: Config) -> Silver:
    textos_ocr = {round(v, 2) for l in lineas for v in importes_en(l.texto)}
    textos_ocr |= {-v for v in textos_ocr}

    s_cuadra = 1.0 if cuadra(ex, cfg) else 0.0
    s_ocr = sum(l.score for l in lineas) / len(lineas) if lineas else 0.0
    s_en_texto = (
        sum(round(p.importe, 2) in textos_ocr for p in ex.productos) / len(ex.productos) if ex.productos else 0.0
    )
    s_total = 1.0 if ex.total is not None and round(ex.total, 2) in textos_ocr else 0.0
    s_completo = sum(x is not None for x in (ex.tienda, ex.fecha, ex.total)) / 3
    senales = {
        "cuadra": s_cuadra,
        "ocr": round(s_ocr, 4),
        "en_texto": round(s_en_texto, 4),
        "total_en_texto": s_total,
        "completo": round(s_completo, 4),
    }
    nota = round(sum(cfg.pesos[k] * v for k, v in senales.items()), 4)

    motivos = list(ex.avisos)
    if not ex.productos:
        motivos.append("sin_productos")
    if not s_cuadra:
        motivos.append("no_cuadra" if ex.total is not None and ex.productos else "sin_total_o_productos")
    if ex.productos and s_en_texto < 1:
        motivos.append("importe_no_en_texto")
    if nota < cfg.umbral_nota:
        motivos.append(f"nota_baja<{cfg.umbral_nota}")
    if not all(_cantidad_precio_ok(p, cfg) for p in ex.productos):
        motivos.append("cantidad_x_precio_no_coincide")

    return Silver(
        ticket_id=ticket_id,
        tienda=ex.tienda,
        fecha=ex.fecha,
        hora=ex.hora,
        productos=ex.productos,
        total=ex.total,
        nota=nota,
        revisar=bool(motivos),
        tienda_origen=ex.tienda_origen,
        fecha_origen=ex.fecha_origen,
        total_origen=ex.total_origen,
        motivos_revision=motivos,
        senales=senales,
        metodo=ex.metodo,
    )


def silver_invalido(ticket_id: str, error: ValidationError | Exception) -> Silver:
    """Si la validación de tipos falla, el ticket se conserva marcado para revisión."""
    return Silver(
        ticket_id=ticket_id,
        nota=0.0,
        revisar=True,
        motivos_revision=[f"validacion_tipos: {str(error).splitlines()[0][:120]}"],
    )
