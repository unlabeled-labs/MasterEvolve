"""Proveedor LLM compatible con OpenAI, con la API simulada (sin red)."""
import json

import httpx

from ocr2json import llm
from ocr2json.config import Config
from ocr2json.structure import Fila

FILAS = [
    Fila(1, "MERCADONA S.A.", [0]),
    Fila(2, "10/12/2026 18:32", [1]),
    Fila(3, "LECHE ENTERA 0,89", [2]),
    Fila(4, "2 x 1,20 PAN 2,40", [3]),
    Fila(5, "TOTAL 3,29", [4]),
]

RESPUESTA = {
    "tienda": "MERCADONA S.A.", "tienda_fila": 1, "fecha": "2026-12-10", "fecha_fila": 2, "hora": "18:32",
    "total": 3.29, "total_fila": 5,
    "productos": [
        {"filas": [3], "nombre": "LECHE ENTERA", "importe": 0.89},
        {"filas": [4], "nombre": "PAN", "cantidad": 2, "unidad": "ud", "precio_unitario": 1.2, "importe": 2.4},
    ],
}


def test_proveedor_openai(monkeypatch):
    cfg = Config(llm_provider="openai", llm_base_url="https://api.test/v1", llm_api_key="k", llm_model="m")
    peticiones = []

    def falso_post(url, json=None, headers=None, timeout=None):
        peticiones.append(json["response_format"]["type"])
        req = httpx.Request("POST", url)
        if json["response_format"]["type"] == "json_schema":  # simula un modelo sin salida estructurada
            return httpx.Response(400, request=req, json={"error": "unsupported"})
        assert headers == {"Authorization": "Bearer k"} and url.endswith("/chat/completions")
        contenido = "```json\n" + __import__("json").dumps(RESPUESTA) + "\n```"
        return httpx.Response(200, request=req, json={"choices": [{"message": {"content": contenido}}]})

    monkeypatch.setattr(llm.httpx, "post", falso_post)
    ex = llm.extraer(FILAS, cfg)
    assert peticiones == ["json_schema", "json_object"]
    assert ex is not None and ex.metodo == "llm"
    assert ex.tienda == "MERCADONA S.A." and ex.total == 3.29 and ex.total_origen == [4]
    assert [p.nombre for p in ex.productos] == ["LECHE ENTERA", "PAN"]
    assert ex.productos[1].origen == [3]


def test_proveedor_openai_error_devuelve_none(monkeypatch):
    cfg = Config(llm_provider="openai", llm_base_url="https://api.test/v1", llm_api_key="k", llm_model="m")
    monkeypatch.setattr(
        llm.httpx, "post",
        lambda url, **kw: httpx.Response(429, request=httpx.Request("POST", url), json={"error": "limit"}),
    )
    assert llm.extraer(FILAS, cfg) is None


def test_openai_sin_clave_no_disponible():
    assert llm.disponible(Config(llm_provider="openai", llm_api_key=""))[0] is False
