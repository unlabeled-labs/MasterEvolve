"""Fallback de estructuración con un LLM.

Proveedores (LLM_PROVIDER): "ollama" (local, por defecto Qwen2.5 1.5B) u "openai" (cualquier API compatible
con OpenAI /chat/completions, p. ej. opencode, OpenAI u OpenRouter; requiere LLM_BASE_URL y LLM_API_KEY).

El LLM solo interpreta el texto de las filas OCR; no asigna la nota. Su salida se valida con
Pydantic y se refiere a filas por número, así se conserva la trazabilidad (`origen`).
"""
from __future__ import annotations

import json
from datetime import date
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from .config import Config
from .models import Producto
from .normalize import importes_en
from .structure import Extraccion, Fila

SISTEMA = (
    "Eres un extractor de datos de tickets de supermercado españoles (euros). "
    "Recibes las filas de texto de un ticket numeradas como [n]. Devuelve SOLO JSON. "
    "Reglas: no inventes datos; copia los nombres tal cual, sin expandir abreviaturas; "
    "los importes usan punto decimal; los descuentos/promociones son productos con tipo 'descuento' "
    "e importe negativo; las devoluciones llevan importe negativo; un producto al peso usa unidad 'kg' "
    "y puede ocupar dos filas (nombre y 'peso x precio/kg'); '2 x 0,85' es cantidad 2 y precio_unitario 0.85. "
    "IVA, pago, entregado y cambio NO son productos. 'total' es el total impreso, sin recalcular. "
    "En 'filas' indica los números de fila de los que sale cada dato."
)


class _Prod(BaseModel):
    filas: list[int]
    nombre: str
    tipo: Literal["producto", "descuento"] = "producto"
    cantidad: float | None = None
    unidad: Literal["ud", "kg"] | None = None
    precio_unitario: float | None = None
    importe: float


class _Resp(BaseModel):
    tienda: str | None = None
    tienda_fila: int | None = None
    fecha: date | None = None
    fecha_fila: int | None = None
    hora: str | None = None
    total: float | None = None
    total_fila: int | None = None
    productos: list[_Prod] = []


def _esquema() -> dict:
    return _Resp.model_json_schema()


def _cabeceras(cfg: Config) -> dict:
    return {"Authorization": f"Bearer {cfg.llm_api_key}"} if cfg.llm_api_key else {}


def disponible(cfg: Config) -> tuple[bool, str]:
    """Comprueba que el proveedor responde y que el modelo existe."""
    if cfg.llm_provider == "openai":
        if not cfg.llm_api_key:
            return False, "Falta LLM_API_KEY"
        try:
            r = httpx.get(f"{cfg.llm_base_url}/models", headers=_cabeceras(cfg), timeout=10)
            r.raise_for_status()
        except httpx.HTTPError as e:
            return False, f"API no responde en {cfg.llm_base_url} ({type(e).__name__})"
        ids = {m.get("id") for m in r.json().get("data", [])}
        if ids and cfg.llm_model not in ids:
            return False, f"Modelo {cfg.llm_model} no ofrecido por {cfg.llm_base_url}"
        return True, "ok"
    try:
        r = httpx.get(f"{cfg.ollama_url}/api/tags", timeout=5)
        r.raise_for_status()
    except httpx.HTTPError as e:
        return False, f"Ollama no responde en {cfg.ollama_url} ({type(e).__name__})"
    nombres = {m["name"] for m in r.json().get("models", [])}
    if cfg.llm_model not in nombres and f"{cfg.llm_model}:latest" not in nombres:
        return False, f"Modelo {cfg.llm_model} no descargado (ollama pull {cfg.llm_model})"
    return True, "ok"


def _json_de(texto: str) -> dict:
    """Extrae el objeto JSON aunque el modelo lo envuelva en ```json ... ``` o añada texto."""
    texto = texto.strip()
    ini, fin = texto.find("{"), texto.rfind("}")
    return json.loads(texto[ini : fin + 1] if ini != -1 and fin > ini else texto)


def _llamar(mensajes: list[dict], cfg: Config) -> dict:
    """Devuelve el JSON crudo de la respuesta del proveedor configurado."""
    if cfg.llm_provider == "openai":
        cuerpo = {
            "model": cfg.llm_model,
            "temperature": 0,
            "messages": mensajes,
            "response_format": {"type": "json_schema", "json_schema": {"name": "ticket", "schema": _esquema()}},
        }
        r = httpx.post(f"{cfg.llm_base_url}/chat/completions", json=cuerpo, headers=_cabeceras(cfg),
                       timeout=cfg.llm_timeout)
        if r.status_code == 400:  # el modelo no admite json_schema: pedir JSON libre (el esquema va en el prompt)
            cuerpo["response_format"] = {"type": "json_object"}
            r = httpx.post(f"{cfg.llm_base_url}/chat/completions", json=cuerpo, headers=_cabeceras(cfg),
                           timeout=cfg.llm_timeout)
        r.raise_for_status()
        return _json_de(r.json()["choices"][0]["message"]["content"] or "")
    cuerpo = {
        "model": cfg.llm_model,
        "stream": False,
        "format": _esquema(),
        "options": {"temperature": 0, "num_ctx": 4096},
        "messages": mensajes,
    }
    if cfg.llm_model.startswith("qwen3"):
        cuerpo["think"] = False  # sin modo razonamiento: más rápido y JSON estricto
    r = httpx.post(f"{cfg.ollama_url}/api/chat", json=cuerpo, timeout=cfg.llm_timeout)
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])


def extraer(filas: list[Fila], cfg: Config) -> Extraccion | None:
    """Devuelve una Extraccion hecha por el LLM, o None si no está disponible o la salida no es válida."""
    if not filas:
        return None
    texto = "\n".join(f"[{f.idx}] {f.texto}" for f in filas)
    sistema = SISTEMA
    if cfg.llm_provider == "openai":  # no todos los modelos aplican response_format: el esquema va también aquí
        sistema += " Esquema JSON de la respuesta: " + json.dumps(_esquema(), ensure_ascii=False)
    mensajes = [
        {"role": "system", "content": sistema},
        {"role": "user", "content": f"Filas del ticket:\n{texto}"},
    ]
    try:
        resp = _Resp.model_validate(_llamar(mensajes, cfg))
    except (httpx.HTTPError, ValidationError, KeyError, IndexError, TypeError, ValueError):
        return None

    por_idx = {f.idx: f for f in filas}

    def ids(idxs: list[int] | int | None) -> list[int]:
        if idxs is None:
            return []
        idxs = [idxs] if isinstance(idxs, int) else idxs
        return sorted({i for n in idxs if n in por_idx for i in por_idx[n].ids})

    ex = Extraccion(metodo="llm")
    ex.tienda = (resp.tienda or "").strip() or None
    ex.tienda_origen = ids(resp.tienda_fila)
    ex.fecha, ex.fecha_origen, ex.hora = resp.fecha, ids(resp.fecha_fila), resp.hora
    ex.total = resp.total
    ex.total_origen = ids(resp.total_fila)
    if ex.total is not None and not ex.total_origen:  # buscar la fila que contiene el total
        for f in reversed(filas):
            if round(ex.total, 2) in {round(v, 2) for v in importes_en(f.texto)}:
                ex.total_origen = list(f.ids)
                break
    for i, p in enumerate(resp.productos, 1):
        if not p.nombre.strip():
            continue
        imp = -abs(p.importe) if p.tipo == "descuento" else p.importe
        ex.productos.append(
            Producto(
                linea=i, tipo=p.tipo, nombre=p.nombre.strip(), cantidad=p.cantidad, unidad=p.unidad,
                precio_unitario=p.precio_unitario, importe=imp, origen=ids(p.filas),
            )
        )
    return ex
