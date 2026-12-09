"""Esquemas Pydantic de bronze y silver (ver especificaciones)."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


# ---------- Bronze ----------
class Candidato(BaseModel):
    modelo: str
    texto: str
    score: float = Field(ge=0, le=1)


class Linea(BaseModel):
    id: int
    texto: str  # texto elegido (consenso entre modelos si hay varios)
    box: list[list[float]]  # cuatro puntos (x, y) en píxeles
    score: float = Field(ge=0, le=1)
    candidatos: list[Candidato] = Field(default_factory=list)  # lectura sin transformar de cada modelo


class Bronze(BaseModel):
    ticket_id: str
    imagen: str  # imagen procesada sobre la que se calculan las cajas
    lineas: list[Linea]


# ---------- Silver ----------
class Producto(BaseModel):
    linea: int  # orden en el ticket
    tipo: Literal["producto", "descuento"] = "producto"
    nombre: str = Field(min_length=1)
    cantidad: float | None = None
    unidad: Literal["ud", "kg"] | None = None
    precio_unitario: float | None = None
    importe: float  # descuentos en negativo
    origen: list[int] = Field(default_factory=list)  # ids de líneas bronze


class Silver(BaseModel):
    ticket_id: str
    tienda: str | None = None
    fecha: date | None = None
    hora: str | None = None
    productos: list[Producto] = Field(default_factory=list)
    total: float | None = None  # total impreso, no recalculado
    nota: float = Field(ge=0, le=1)
    revisar: bool
    # Trazabilidad de los campos de cabecera
    tienda_origen: list[int] = Field(default_factory=list)
    fecha_origen: list[int] = Field(default_factory=list)
    total_origen: list[int] = Field(default_factory=list)
    # Información de apoyo a la revisión
    motivos_revision: list[str] = Field(default_factory=list)
    senales: dict[str, float] = Field(default_factory=dict)
    metodo: Literal["reglas", "llm"] = "reglas"
