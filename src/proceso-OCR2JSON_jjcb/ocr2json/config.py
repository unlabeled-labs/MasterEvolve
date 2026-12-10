"""Configuración del pipeline. Todo se puede sobrescribir con variables de entorno."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

# <repo>/src/proceso-OCR2JSON_jjcb/ocr2json/config.py -> <repo>
_p = Path(__file__).resolve().parents
REPO_ROOT = _p[3] if len(_p) > 3 else Path.cwd()  # en Docker se usa TICKETS_DATA_DIR


def _env_path(name: str, default: Path) -> Path:
    return Path(os.environ.get(name, default))


@dataclass(frozen=True)
class Config:
    data_dir: Path = field(default_factory=lambda: _env_path("TICKETS_DATA_DIR", REPO_ROOT / "data"))
    # "ollama" (local) u "openai" (cualquier API compatible con OpenAI: opencode, OpenAI, OpenRouter...)
    llm_provider: str = os.environ.get("LLM_PROVIDER", "ollama").lower()
    ollama_url: str = os.environ.get("OLLAMA_URL", "http://localhost:11434")
    llm_base_url: str = os.environ.get("LLM_BASE_URL", "https://opencode.ai/inference/openai/v1").rstrip("/")
    llm_api_key: str = field(default=os.environ.get("LLM_API_KEY", ""), repr=False)
    llm_model: str = os.environ.get("LLM_MODEL", "qwen2.5:1.5b")
    llm_timeout: float = float(os.environ.get("LLM_TIMEOUT", "180"))
    use_llm: bool = os.environ.get("USE_LLM", "0") not in ("0", "false", "no")
    ocr_lang: str = os.environ.get("OCR_LANG", "es")
    # Reconocedores que votan sobre cada caja (el primero también detecta). v6 = multilingüe, v5latin/v5en = solo latinos.
    ocr_modelos: tuple = tuple(os.environ.get("OCR_MODELOS", "v6,v5latin").split(","))
    # Tolerancias y umbrales del spec
    tolerancia: float = 0.01
    umbral_nota: float = 0.85
    # Pesos de la nota (propuesta inicial sin calibrar)
    pesos: dict = field(
        default_factory=lambda: {
            "cuadra": 0.35,
            "ocr": 0.20,
            "en_texto": 0.20,
            "total_en_texto": 0.15,
            "completo": 0.10,
        }
    )

    @property
    def raw(self) -> Path:
        return self.data_dir / "raw"

    @property
    def procesadas(self) -> Path:
        return self.data_dir / "procesadas"

    @property
    def bronze(self) -> Path:
        return self.data_dir / "bronze"

    @property
    def silver(self) -> Path:
        return self.data_dir / "silver"

    @property
    def revision(self) -> Path:
        return self.data_dir / "revision"

    @property
    def correcciones(self) -> Path:
        return self.data_dir / "correcciones.json"
