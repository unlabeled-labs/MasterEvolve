"""Interfaz de línea de comandos: check | run | review | corregir | ajuste."""
from __future__ import annotations

import argparse
from pathlib import Path

from . import doctor, review
from .config import Config


def main(argv: list[str] | None = None) -> int:
    cfg = Config()
    ap = argparse.ArgumentParser(prog="ocr2json", description="Tickets (imagen) -> bronze -> silver")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("check", help="valida las dependencias del modo local")

    p = sub.add_parser("run", help="procesa las imágenes de una carpeta (o un fichero)")
    p.add_argument("entrada", nargs="?", type=Path, default=cfg.raw)
    p.add_argument("--con-llm", dest="con_llm", action="store_true", help="activa el fallback LLM (Ollama); por defecto solo reglas")
    p.add_argument("--sin-check", action="store_true", help="omite la validación previa (útil en Docker)")

    p = sub.add_parser("review", help="resalta las cajas de origen de un ticket")
    p.add_argument("ticket_id")

    p = sub.add_parser("corregir", help="registra una corrección manual (no modifica bronze)")
    p.add_argument("ticket_id")
    p.add_argument("campo", help="tienda | fecha | total | productos[i].nombre | productos[i].importe")
    p.add_argument("valor")

    sub.add_parser("ajuste", help="grado de ajuste: campos corregidos / revisados")

    a = ap.parse_args(argv)

    if a.cmd == "check":
        return 0 if doctor.informe(doctor.comprobar(cfg)) else 1

    if a.cmd == "run":
        usar_llm = cfg.use_llm or a.con_llm
        if not a.sin_check and not doctor.informe(doctor.comprobar(cfg, con_llm=usar_llm, entrada=a.entrada)):
            print("\nHay requisitos críticos sin cumplir; corrígelos y vuelve a ejecutar.")
            return 1
        from .pipeline import procesar_carpeta
        from .llm import disponible

        if usar_llm and not disponible(cfg)[0]:
            print("Aviso: LLM no disponible, se usan solo reglas.")
            usar_llm = False
        res = procesar_carpeta(a.entrada, cfg, usar_llm)
        if not res:
            print(f"No se encontraron imágenes en {a.entrada}")
            return 1
        for r in res:
            marca = "REVISAR" if r.revisar else "ok"
            extra = f" ({', '.join(r.motivos)})" if r.motivos else ""
            print(f"{r.ticket_id}  nota={r.nota:.2f}  {marca}  [{r.metodo}]{extra}")
        print(f"\n{len(res)} ticket(s). Bronze: {cfg.bronze}  Silver: {cfg.silver}")
        return 0

    if a.cmd == "review":
        salida, campos = review.resaltar(cfg, a.ticket_id)
        for campo, (valor, ids) in campos.items():
            print(f"{campo:24} {valor:30} líneas {ids}")
        print(f"\nImagen con cajas: {salida}")
        return 0

    if a.cmd == "corregir":
        print(review.corregir(cfg, a.ticket_id, a.campo, a.valor))
        return 0

    if a.cmd == "ajuste":
        c, r, g = review.grado_ajuste(cfg)
        print(f"Corregidos {c} de {r} campos revisados" + (f" -> ajuste {g:.1%}" if g is not None else ""))
        return 0
    return 2
