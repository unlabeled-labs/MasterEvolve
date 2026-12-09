"""Paso 5: estructuración con reglas (agrupar cajas en filas y extraer campos con regex).

Cada campo conserva los ids de las líneas bronze de las que procede (`origen`).
"""
from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from datetime import date

from .models import Linea, Producto
from .normalize import IMPORTE_RE, limpiar, parse_fecha, parse_hora, parse_importe


@dataclass
class Fila:
    idx: int
    texto: str
    ids: list[int]


@dataclass
class Extraccion:
    tienda: str | None = None
    tienda_origen: list[int] = field(default_factory=list)
    fecha: date | None = None
    fecha_origen: list[int] = field(default_factory=list)
    hora: str | None = None
    productos: list[Producto] = field(default_factory=list)
    total: float | None = None
    total_origen: list[int] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    metodo: str = "reglas"


# ---------- Agrupación en filas ----------
def agrupar_filas(lineas: list[Linea]) -> list[Fila]:
    """Une cajas que están a la misma altura en una fila de texto, ordenada de izquierda a derecha."""
    if not lineas:
        return []
    datos = []
    for l in lineas:
        ys = [p[1] for p in l.box]
        xs = [p[0] for p in l.box]
        datos.append((sum(ys) / 4, min(xs), max(ys) - min(ys), l))
    umbral = 0.6 * statistics.median(d[2] for d in datos)
    datos.sort(key=lambda d: d[0])
    grupos: list[list[tuple]] = []
    for d in datos:
        if grupos and d[0] - statistics.mean(g[0] for g in grupos[-1]) <= umbral:
            grupos[-1].append(d)
        else:
            grupos.append([d])
    filas = []
    for i, g in enumerate(grupos):
        g.sort(key=lambda d: d[1])
        filas.append(Fila(i, limpiar(" ".join(d[3].texto for d in g)), [d[3].id for d in g]))
    return filas


# ---------- Patrones ----------
TOTAL_RE = re.compile(r"(?<![A-ZÁÉÍÓÚ])TOTAL\b|\bA PAGAR\b", re.I)
SUBTOTAL_RE = re.compile(r"SUB\s?TOTAL", re.I)
NO_PRODUCTO_RE = re.compile(
    r"\b(IVA|I\.V\.A|BASE|CUOTA|ENTREGADO|CAMBIO|TARJETA|EFECTIVO|VISA|MASTERCARD|SUB\s?TOTAL|NIF|CIF|N\.I\.F|"
    r"TEL|TFNO|FACTURA|TICKET|DESCRIPCI[OÓ]N|ART[IÍ]CULOS|OPERADOR|CAJERO|CAJA|GRACIAS|PAGO)(?![A-Za-zÁÉÍÓÚáéíóú])",
    re.I,
)
CABECERA_NO_TIENDA_RE = re.compile(r"\b(NIF|CIF|N\.I\.F|TEL|TFNO|C/|CALLE|AVDA|AVENIDA|PLAZA|FACTURA|TICKET|\d{5})\b", re.I)
DESCUENTO_RE = re.compile(r"\b(DTO|DESC|DESCUENTO|PROMO|PROMOCI[OÓ]N|OFERTA|CUP[OÓ]N|AHORRO|2\s?X\s?1)\b", re.I)
PESO_RE = re.compile(r"(\d+[.,]\d{1,3})\s*kg\.?\s*[xX*]?\s*(\d+[.,]\d{2})(?:\s*(?:€|eur)?\s*/\s*kg)?", re.I)
CANT_RE = re.compile(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*[xX*]\s*(\d+[.,]\d{2})(?!\d)")
CANT_INICIAL_RE = re.compile(r"^\s*(\d{1,2})\s+(?=[^\d\s])")
# Ticket en columnas: "NOMBRE [cant] precio_unitario importe" (la cantidad puede faltar si el OCR la pierde)
COLUMNAS_RE = re.compile(
    r"^(?P<n>.*?\S)\s+(?:(?P<q>\d{1,3}(?:[.,]\d{1,3})?)\s+)?(?P<pu>\d+[.,]\d{2})\s+(?P<imp>-?\d+[.,]\d{2})\s*(?:€|[A-D])?$"
)
LEGAL_RE = re.compile(r"\b(S\.?\s?[AL]\.?|S\.?L\.?U\.?|S\.?COOP)\b", re.I)
# Cola tras el importe: '€', letra de IVA (el OCR a veces la confunde: H, 日...) o '21%'
COLA_RE = re.compile(r"^\s*(?:€|eur|[A-Za-z日]{1,2}|\d{1,2}(?:[.,]\d+)?\s*%)?\s*$", re.I)
# Formato Lidl: "0,79x 2 1,58 D" = precio unitario, 'x', cantidad, importe
PU_X_CANT_RE = re.compile(r"(?<![\d.,])(\d+[.,]\d{2})\s*[xX]\s*(\d{1,3})(?!\d)")
# Fin de la zona de productos / pago
FIN_ZONA_RE = re.compile(r"^\W*(?:ENTREGA|ENTREGADO|IVA\s?%|RECIBO|IMP[.,]?\s?:)", re.I)
CAMBIO_RE = re.compile(r"\bCAMBIO\b", re.I)
# Confusiones habituales del OCR dentro de un importe
CONFUSION = str.maketrans({"O": "0", "o": "0", "l": "1", "I": "1", "/": "7", "h": "8", "H": "8", "S": "5", "s": "5", "B": "8"})
TOKEN_DUDOSO_RE = re.compile(r"(?<![\w])(\d{1,3})[,.]([\dOolI/hHSsB]{2})(?![\dA-Za-z])")


def _importe_final(texto: str) -> tuple[float, int] | None:
    """Importe al final de la fila (tolera '€', letra de IVA, '%' o signo '-' final)."""
    ms = list(IMPORTE_RE.finditer(texto))
    if not ms:
        return None
    m = ms[-1]
    cola = texto[m.end():]
    neg_final = cola.startswith("-")
    if neg_final:
        cola = cola[1:]
    if not COLA_RE.match(cola):
        return None
    v = parse_importe(m.group(0))
    if v is None:
        return None
    return (-abs(v) if neg_final else v), m.start()


def _detalle(texto: str):
    """Devuelve (cantidad, unidad, precio_unitario, span) para '2 x 0,85' o '0,520 kg x 3,99 €/kg'."""
    m = PESO_RE.search(texto)
    if m:
        return float(m.group(1).replace(",", ".")), "kg", parse_importe(m.group(2)), m.span()
    m = CANT_RE.search(texto)
    if m:
        return float(m.group(1).replace(",", ".")), "ud", parse_importe(m.group(2)), m.span()
    m = PU_X_CANT_RE.search(texto)
    if m:
        return float(m.group(2)), "ud", parse_importe(m.group(1)), m.span()
    return None


def _nombre(texto: str, quitar: list[tuple[int, int]]) -> str:
    for a, b in sorted(quitar, reverse=True):
        texto = texto[:a] + " " + texto[b:]
    texto = CANT_INICIAL_RE.sub("", texto)
    return limpiar(texto.strip(" -·*"))


def _reparar_fila(texto: str) -> str:
    """Corrige confusiones típicas del OCR en importes: '1,/9' -> '1,79', '0, 74' -> '0,74'."""
    texto = re.sub(r"(?<=\d)([,.])\s+(?=\d)", r"\1", texto)
    return TOKEN_DUDOSO_RE.sub(
        lambda m: f"{m.group(1)},{m.group(2).translate(CONFUSION)}" if not m.group(2).isdigit() else m.group(0), texto
    )


# ---------- Extracción ----------
def estructurar(lineas: list[Linea], tolerancia: float = 0.01) -> Extraccion:
    """Reglas sobre el texto tal cual; si no cuadra con el total, reintenta reparando dígitos
    confundidos y solo acepta la reparación si mejora el resultado (cuadra)."""
    filas = agrupar_filas(lineas)
    ex = extraer_de_filas(filas)
    if _cuadra(ex, tolerancia) or ex.total is None:
        return ex
    rec = _recortar_en_total(ex, tolerancia)
    if rec is not None:
        return rec
    rep = extraer_de_filas([Fila(f.idx, _reparar_fila(f.texto), f.ids) for f in filas])
    if _cuadra(rep, tolerancia):
        rep.avisos.append("importes_reparados_por_ocr")
        return rep
    return ex


def _recortar_en_total(ex: Extraccion, tol: float) -> Extraccion | None:
    """Si una filas de total mal leída se coló como producto, la suma acumulada alcanza el total
    antes de acabar la lista: se descartan los productos posteriores."""
    acum = 0.0
    for i, p in enumerate(ex.productos):
        acum += p.importe
        if round(abs(acum - ex.total), 2) < tol and i < len(ex.productos) - 1:
            ex.productos = ex.productos[: i + 1]
            ex.avisos.append("productos_recortados_donde_la_suma_alcanza_el_total")
            return ex
    return None


def _cuadra(ex: Extraccion, tol: float) -> bool:
    return bool(ex.productos) and ex.total is not None and round(abs(sum(p.importe for p in ex.productos) - ex.total), 2) < tol


def extraer_de_filas(filas: list[Fila]) -> Extraccion:
    ex = Extraccion()

    # Total: última fila con "TOTAL" (no subtotal) que lleve importe.
    fin = len(filas)
    for f in reversed(filas):
        if TOTAL_RE.search(f.texto) and not SUBTOTAL_RE.search(f.texto):
            imp = _importe_final(f.texto) or _ultimo_importe(f.texto)
            if imp is not None:
                ex.total, ex.total_origen, fin = imp[0], list(f.ids), f.idx
                break

    # Si el "TOTAL" no se leyó: la zona de productos acaba en ENTREGA / IMP.: / tabla de IVA / RECIBO.
    # El total se toma de "IMP.:" o de "ENTREGA" (esta solo si no hay cambio, es decir, pago exacto).
    marcador = None
    for f in filas:
        if f.idx >= fin:
            break
        if not FIN_ZONA_RE.search(f.texto):
            continue
        marcador = f.idx if marcador is None else marcador
        if ex.total is None and re.match(r"^\W*(ENTREGA|IMP)", f.texto, re.I):
            sig = " ".join(x.texto for x in filas[f.idx + 1 : f.idx + 3])
            imp = _importe_final(f.texto) or _ultimo_importe(f.texto)
            if imp and not CAMBIO_RE.search(sig):
                ex.total, ex.total_origen = imp[0], list(f.ids)
                ex.avisos.append("total_tomado_de_" + ("entrega" if re.match(r"^\W*ENTREGA", f.texto, re.I) else "importe_pagado"))
    if marcador is not None:
        fin = min(fin, marcador)

    # Fecha y hora: primera fila que las contenga.
    for f in filas:
        d = parse_fecha(f.texto)
        if d:
            ex.fecha, ex.fecha_origen, ex.hora = d, list(f.ids), parse_hora(f.texto)
            break

    if ex.hora is None:
        for f in filas:
            if (h := parse_hora(f.texto)):
                ex.hora = h
                break

    # Tienda: primera fila de cabecera con letras que no sea dirección/fiscal/fecha.
    inicio = 0
    cab = []
    for f in filas[:6]:
        es_cab = (
            sum(c.isalpha() for c in f.texto) >= 3
            and not CABECERA_NO_TIENDA_RE.search(f.texto)
            and not parse_fecha(f.texto)
            and not IMPORTE_RE.search(f.texto)
        )
        if es_cab and len(cab) < 2:
            cab.append(f)
            inicio = f.idx + 1
            if LEGAL_RE.search(f.texto):
                break
        elif cab:
            break
    if cab:
        ex.tienda = limpiar(" ".join(f.texto for f in cab))
        ex.tienda_origen = [i for f in cab for i in f.ids]

    # Productos: filas entre la cabecera y el total.
    pendiente: Fila | None = None
    orden = 0
    for f in filas[inicio:fin]:
        t = f.texto
        if NO_PRODUCTO_RE.search(t) or parse_fecha(t):
            pendiente = None
            continue
        col = None if (PESO_RE.search(t) or CANT_RE.search(t)) else COLUMNAS_RE.match(t)
        if col and not NO_PRODUCTO_RE.search(col["n"]):
            q = col["q"]
            pu, imp = parse_importe(col["pu"]), parse_importe(col["imp"])
            cant = float(q.replace(",", ".")) if q else None
            nombre = _nombre(col["n"], [])
            if nombre and pu is not None and imp is not None:
                tipo = "descuento" if DESCUENTO_RE.search(nombre) else "producto"
                orden += 1
                ex.productos.append(
                    Producto(
                        linea=orden, tipo=tipo, nombre=nombre, cantidad=cant,
                        unidad=(None if cant is None else ("kg" if re.search(r"[.,]\d{3}$", q) else "ud")),
                        precio_unitario=pu, importe=-abs(imp) if tipo == "descuento" else imp, origen=f.ids,
                    )
                )
                pendiente = None
                continue
        det = _detalle(t)
        fin_imp = _importe_final(t)
        # Si el único importe de la fila es el precio unitario del detalle, no hay importe de línea.
        if det and fin_imp and fin_imp[1] >= det[3][0] and fin_imp[1] < det[3][1]:
            fin_imp = None
        quitar = [det[3]] if det else []
        if fin_imp:
            quitar.append((fin_imp[1], len(t)))
        nombre = _nombre(t, quitar)
        consecutiva = pendiente is not None and pendiente.idx == f.idx - 1

        if not fin_imp and not det:
            # Nombre sin importe: se espera detalle o importe en la fila siguiente.
            pendiente = Fila(f.idx, nombre, f.ids) if nombre else None
            continue
        if nombre:
            ids = f.ids
        elif consecutiva:
            nombre, ids = pendiente.texto, pendiente.ids + f.ids
        else:
            # Fila de detalle huérfana: completa el producto anterior si no tenía cantidad.
            if det and ex.productos and ex.productos[-1].cantidad is None:
                p = ex.productos[-1]
                p.cantidad, p.unidad, p.precio_unitario = det[0], det[1], det[2]
                p.origen += f.ids
            continue
        if fin_imp:
            importe = fin_imp[0]
        elif det and det[0] is not None and det[2] is not None:
            importe = round(det[0] * det[2], 2)
            ex.avisos.append(f"importe_calculado:{nombre}")
        else:
            pendiente = None
            continue
        tipo = "descuento" if DESCUENTO_RE.search(nombre) else "producto"
        if tipo == "descuento":
            importe = -abs(importe)
        cant = CANT_INICIAL_RE.match(t)
        orden += 1
        ex.productos.append(
            Producto(
                linea=orden,
                tipo=tipo,
                nombre=nombre,
                cantidad=det[0] if det else (float(cant.group(1)) if cant and tipo == "producto" else None),
                unidad=det[1] if det else ("ud" if cant and tipo == "producto" else None),
                precio_unitario=det[2] if det else None,
                importe=importe,
                origen=ids,
            )
        )
        pendiente = None
    return ex


def _ultimo_importe(texto: str) -> tuple[float, int] | None:
    ms = list(IMPORTE_RE.finditer(texto))
    if not ms:
        return None
    v = parse_importe(ms[-1].group(0))
    return (v, ms[-1].start()) if v is not None else None
