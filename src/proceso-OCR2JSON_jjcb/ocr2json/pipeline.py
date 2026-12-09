"""Orquestación del pipeline completo: imagen -> bronze -> silver."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from . import bronze as bronze_io
from . import llm, ocr, preprocess, structure, validate
from .config import Config
from .ingest import listar_imagenes
from .models import Bronze, Silver


@dataclass
class Resultado:
    ticket_id: str
    origen: Path
    bronze: Path
    silver: Path
    nota: float
    revisar: bool
    motivos: list[str]
    metodo: str


def guardar_silver(silver: Silver, carpeta: Path) -> Path:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"{silver.ticket_id}.json"
    ruta.write_text(silver.model_dump_json(indent=2), encoding="utf-8")
    return ruta


def estructurar_bronze(b: Bronze, cfg: Config, usar_llm: bool) -> Silver:
    """Pasos 5-7 a partir de bronze: reglas, LLM si hace falta, normalización y validación."""
    filas = structure.agrupar_filas(b.lineas)
    ex = structure.extraer_de_filas(filas)
    if usar_llm and not (ex.productos and validate.cuadra(ex, cfg)):
        candidato = llm.extraer(filas, cfg)
        if candidato is None:
            ex.avisos.append("llm_no_disponible_o_invalido")
        elif validate.cuadra(candidato, cfg) or not ex.productos:
            ex = candidato
    try:
        return validate.evaluar(b.ticket_id, ex, b.lineas, cfg)
    except ValidationError as e:
        return validate.silver_invalido(b.ticket_id, e)


def procesar_imagen(ticket_id: str, imagen: Path, cfg: Config, usar_llm: bool) -> Resultado:
    procesada = preprocess.preparar(imagen, cfg.procesadas / f"{ticket_id}.png")
    lineas = ocr.reconocer(procesada, cfg.ocr_lang, cfg.ocr_modelos)
    b = Bronze(ticket_id=ticket_id, imagen=_relativa(procesada, cfg), lineas=lineas)
    ruta_b = bronze_io.guardar(b, cfg.bronze)
    s = estructurar_bronze(b, cfg, usar_llm)
    ruta_s = guardar_silver(s, cfg.silver)
    return Resultado(ticket_id, imagen, ruta_b, ruta_s, s.nota, s.revisar, s.motivos_revision, s.metodo)


def _relativa(p: Path, cfg: Config) -> str:
    try:
        return str(p.relative_to(cfg.data_dir))
    except ValueError:
        return str(p)


def procesar_carpeta(entrada: Path, cfg: Config, usar_llm: bool) -> list[Resultado]:
    resultados = []
    for tid, img in listar_imagenes(entrada):
        resultados.append(procesar_imagen(tid, img, cfg, usar_llm))
    if resultados:
        indice = [
            {"ticket_id": r.ticket_id, "nota": r.nota, "revisar": r.revisar, "metodo": r.metodo}
            for r in resultados
        ]
        (cfg.silver / "_indice.json").write_text(json.dumps(indice, indent=2), encoding="utf-8")
    return resultados
