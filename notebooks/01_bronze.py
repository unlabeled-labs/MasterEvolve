from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
from typing import Any, Literal
import requests

# ==============================================================================
# 1. RUTAS Y CONFIGURACIÓN GENERAL
# ==============================================================================
# Anclamos las rutas al archivo actual para que funcione sin importar desde qué carpeta ejecutes.
SCRIPT_PATH = Path(__file__).resolve()
MASTER_EVOLVE_DIR = SCRIPT_PATH.parent.parent  # E:\EVOLVE\TFM\MasterEvolve
ENV_PATH = MASTER_EVOLVE_DIR / "data" / "raw" / ".env"
BRONZE_DIR = MASTER_EVOLVE_DIR / "data" / "bronze" / "superfudis"

DEFAULT_TIMEOUT = 20
DEFAULT_REQUESTS_PER_MINUTE = 3
DEFAULT_RATE_LIMIT_MARGIN_S = 1.5  # Margen extra para evitar rozar el límite de 3 req/min

# Supermercados contemplados en las comparativas de Superfudis
DEFAULT_RETAILERS: list[str] = [
    "Mercadona",
    "Carrefour",
    "Dia",
    "Consum",
    "Eroski",
    "El Corte Inglés",
    "ahorramas",
    "BM",
    "Alcampo",
]

# Cesta base de 8 productos cotidianos (cumple el máximo de 10 ítems de la API)
DEFAULT_BASKET_ITEMS: list[dict[str, Any]] = [
    {"query": "arroz redondo 1 kg", "quantity": 1},
    {"query": "leche entera 1 litro", "quantity": 1},
    {"query": "aceite de oliva virgen extra 1 litro", "quantity": 1},
    {"query": "pasta macarrones 500 g", "quantity": 1},
    {"query": "garbanzos cocidos bote", "quantity": 1},
    {"query": "tomate triturado conserva", "quantity": 1},
    {"query": "cafe molido paquete", "quantity": 1},
    {"query": "lavavajillas liquido", "quantity": 1},
]

# Guarda el instante (monótono) de la última petición para espaciar llamadas consecutivas
_LAST_REQUEST_MONOTONIC: float | None = None


# ==============================================================================
# 2. CARGA DE ENTORNO (.env) Y CONTROL DE RITMO (RATE LIMIT)
# ==============================================================================
def load_env_file(env_path: Path = ENV_PATH) -> None:
    """Carga variables KEY=VALUE desde .env sin sobrescribir variables ya definidas."""
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        # Ignora líneas vacías, comentarios y líneas sin '='
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        # Respetamos variables exportadas previamente en el sistema
        if key and key not in os.environ:
            os.environ[key] = value


def get_api_config() -> tuple[str, str | None]:
    """Obtiene la URL base y el token opcional de Superfudis desde el entorno."""
    load_env_file(ENV_PATH)
    base_url = os.environ.get("SUPERFUDIS_BASE_URL", "").strip().rstrip("/")
    if not base_url:
        raise RuntimeError(
            f"Configura SUPERFUDIS_BASE_URL en {ENV_PATH} o en las variables de entorno."
        )
    # El token es opcional si el endpoint consultado es público
    token = os.environ.get("SUPERFUDIS_BEARER_TOKEN", "").strip() or None
    return base_url, token


def sleep_for_rate_limit(
    requests_per_minute: int = DEFAULT_REQUESTS_PER_MINUTE,
    safety_margin_s: float = DEFAULT_RATE_LIMIT_MARGIN_S,
    *,
    last_request_at: float | None = None,
) -> None:
    """Espera lo necesario para respetar el límite de peticiones por minuto."""
    if requests_per_minute <= 0:
        raise ValueError("`requests_per_minute` debe ser mayor que 0.")
    if safety_margin_s < 0:
        raise ValueError("`safety_margin_s` no puede ser negativo.")

    min_interval_s = (60.0 / requests_per_minute) + safety_margin_s
    if last_request_at is None:
        time.sleep(min_interval_s)
        return

    # Calcula cuánto falta para cumplir el intervalo mínimo desde la última petición
    elapsed_s = time.monotonic() - last_request_at
    remaining_s = min_interval_s - elapsed_s
    if remaining_s > 0:
        print(f"[INFO] Rate limit ({requests_per_minute}/min): esperando {remaining_s:.1f}s...")
        time.sleep(remaining_s)


def _pace_request(
    requests_per_minute: int = DEFAULT_REQUESTS_PER_MINUTE,
    safety_margin_s: float = DEFAULT_RATE_LIMIT_MARGIN_S,
) -> None:
    """Espacia peticiones consecutivas y actualiza la marca temporal monótona."""
    global _LAST_REQUEST_MONOTONIC
    # La primera petición sale sin esperar; las siguientes respetan el intervalo mínimo
    if _LAST_REQUEST_MONOTONIC is not None:
        sleep_for_rate_limit(
            requests_per_minute=requests_per_minute,
            safety_margin_s=safety_margin_s,
            last_request_at=_LAST_REQUEST_MONOTONIC,
        )
    _LAST_REQUEST_MONOTONIC = time.monotonic()


# ==============================================================================
# 3. PETICIONES HTTP Y PERSISTENCIA EN CAPA BRONZE
# ==============================================================================
def request_json(
    method: Literal["GET", "POST"],
    path: str,
    *,
    json_body: dict[str, Any] | None = None,
    max_retries: int = 3,
    backoff_seconds: float = 1.5,
    timeout: int = DEFAULT_TIMEOUT,
    requests_per_minute: int = DEFAULT_REQUESTS_PER_MINUTE,
    safety_margin_s: float = DEFAULT_RATE_LIMIT_MARGIN_S,
) -> tuple[int, Any]:
    """Ejecuta GET o POST con control de ritmo, reintentos ante 429/5xx y devuelve (status, payload)."""
    base_url, token = get_api_config()
    url = f"{base_url}/{path.lstrip('/')}"
    headers: dict[str, str] = {
        "Accept": "application/json",
        "User-Agent": "Ahorrando-TFG-Bronze/1.0",
    }
    if method == "POST":
        headers["Content-Type"] = "application/json"
    if token:
        headers["Authorization"] = f"Bearer {token}"

    for attempt in range(1, max_retries + 1):
        _pace_request(
            requests_per_minute=requests_per_minute,
            safety_margin_s=safety_margin_s,
        )
        try:
            response = requests.request(
                method=method,
                url=url,
                json=json_body,
                headers=headers,
                timeout=timeout,
            )
            # Reintenta ante límite de peticiones (429) o fallos temporales del servidor (5xx)
            if response.status_code == 429 or response.status_code >= 500:
                if attempt == max_retries:
                    response.raise_for_status()
                retry_after = response.headers.get("Retry-After", "").strip()
                wait_s = (
                    float(retry_after)
                    if retry_after.isdigit()
                    else backoff_seconds * (2 ** (attempt - 1))
                )
                print(f"[WARN] HTTP {response.status_code} en {path}. Reintentando en {wait_s:.1f}s...")
                time.sleep(wait_s)
                continue

            # Si el cuerpo no es JSON válido, conservamos el texto crudo para no perder evidencia
            try:
                payload: Any = response.json()
            except ValueError:
                payload = {"raw_text": response.text}

            return response.status_code, payload

        except requests.RequestException as exc:
            if attempt == max_retries:
                raise RuntimeError(f"Fallo de red en {method} {url}: {exc}") from exc
            wait_s = backoff_seconds * (2 ** (attempt - 1))
            print(f"[WARN] Error de red ({exc}). Reintentando en {wait_s:.1f}s...")
            time.sleep(wait_s)

    raise RuntimeError("No se pudo completar la petición.")


def save_bronze_record(
    endpoint: str,
    prefix: str,
    status_code: int,
    raw_response: Any,
    request_payload: dict[str, Any] | None = None,
    output_dir: Path = BRONZE_DIR,
) -> Path:
    """Guarda metadatos de ingesta y respuesta cruda en un JSON dentro de Bronze."""
    output_dir.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc)
    stamp = now_utc.strftime("%Y%m%dT%H%M%SZ")
    out_file = output_dir / f"{prefix}_{stamp}.json"

    # Separamos metadatos de trazabilidad de la respuesta tal cual llega de la API
    document = {
        "bronze_metadata": {
            "layer": "bronze",
            "source": "superfudis_api_v0_2_0",
            "use_case": "ahorrando_basket_and_catalog_audit",
            "ingested_at_utc": now_utc.isoformat(),
            "endpoint": endpoint,
            "request_payload": request_payload,
            "http_status": status_code,
        },
        "raw_response": raw_response,
    }
    out_file.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_file


def _run_and_persist(
    method: Literal["GET", "POST"],
    endpoint: str,
    prefix: str,
    *,
    json_body: dict[str, Any] | None = None,
    label: str = "",
) -> Path:
    """Ejecuta una petición, guarda el registro en Bronze y muestra el resultado."""
    status_code, payload = request_json(method, endpoint, json_body=json_body)
    saved = save_bronze_record(
        endpoint=endpoint,
        prefix=prefix,
        status_code=status_code,
        raw_response=payload,
        request_payload=json_body,
    )
    info = f" ({label})" if label else ""
    print(f"[OK] {endpoint}{info} -> HTTP {status_code} | guardado en {saved}")
    return saved


# ==============================================================================
# 4. ENDPOINTS DE CATÁLOGO Y COMPARATIVA DE CESTA
# ==============================================================================
def fetch_private_label_status() -> Path:
    """Consulta GET /site/catalog/private-label-status y persiste en Bronze."""
    return _run_and_persist(
        "GET",
        "/site/catalog/private-label-status",
        "private_label_status",
    )


def fetch_catalog_search(query: str, private_label_only: bool = False) -> Path:
    """Consulta POST /site/catalog/search (2..120 chars) y persiste en Bronze."""
    clean_query = query.strip()
    if not 2 <= len(clean_query) <= 120:
        raise ValueError("`query` debe tener entre 2 y 120 caracteres.")

    body = {
        "query": clean_query,
        "private_label_only": private_label_only,
    }
    return _run_and_persist(
        "POST",
        "/site/catalog/search",
        "catalog_search",
        json_body=body,
        label=f"query={clean_query!r}, private_label_only={private_label_only}",
    )


def fetch_catalog_page(
    *,
    category_id: int | None = None,
    product_type_id: int | None = None,
    retailers: list[str] | None = None,
    group_offset: int = 0,
    sort: Literal["relevance", "difference"] = "difference",
    private_label_only: bool = False,
) -> Path:
    """Consulta POST /site/catalog/page validando límites del schema y persiste en Bronze."""
    # Validaciones locales alineadas con el OpenAPI para evitar errores 422 innecesarios
    if category_id is not None and category_id < 1:
        raise ValueError("`category_id` debe ser >= 1.")
    if product_type_id is not None and product_type_id < 1:
        raise ValueError("`product_type_id` debe ser >= 1.")
    if not 0 <= group_offset <= 100000:
        raise ValueError("`group_offset` debe estar entre 0 y 100000.")

    clean_retailers = (
        [r.strip() for r in retailers if isinstance(r, str) and r.strip()]
        if retailers is not None
        else []
    )
    if len(clean_retailers) > 9:
        raise ValueError("`retailers` admite como máximo 9 elementos.")

    body: dict[str, Any] = {
        "category_id": category_id,
        "product_type_id": product_type_id,
        "retailers": clean_retailers,
        "group_offset": group_offset,
        "sort": sort,
        "private_label_only": private_label_only,
    }
    return _run_and_persist(
        "POST",
        "/site/catalog/page",
        "catalog_page",
        json_body=body,
        label=f"sort={sort}, private_label_only={private_label_only}",
    )


def compare_basket_bronze(
    items: list[dict[str, Any]] | None = None,
    retailers: list[str] | None = None,
    include_delivery: bool = False,
) -> Path:
    """Consulta POST /api/v1/compare-basket (1..10 items) y persiste en Bronze."""
    target_items = DEFAULT_BASKET_ITEMS if items is None else items
    target_retailers = DEFAULT_RETAILERS if retailers is None else retailers

    if not isinstance(target_items, list) or not 1 <= len(target_items) <= 10:
        raise ValueError("`items` debe ser una lista de entre 1 y 10 productos.")

    # Valida cada producto de la cesta antes de enviar la petición
    validated_items: list[dict[str, Any]] = []
    for item in target_items:
        if not isinstance(item, dict):
            raise ValueError("Cada elemento de `items` debe ser un diccionario.")
        query_val = item.get("query")
        if not isinstance(query_val, str) or not 2 <= len(query_val.strip()) <= 120:
            raise ValueError("Cada `query` en `items` debe tener entre 2 y 120 caracteres.")

        qty_val = item.get("quantity", 1)
        if isinstance(qty_val, bool) or not isinstance(qty_val, (int, float)) or qty_val <= 0:
            raise ValueError("Cada `quantity` en `items` debe ser un número mayor que 0.")

        validated_items.append(
            {
                "query": query_val.strip(),
                "quantity": qty_val,
            }
        )

    clean_retailers = [
        r.strip() for r in target_retailers if isinstance(r, str) and r.strip()
    ]
    if not clean_retailers or len(clean_retailers) > 9:
        raise ValueError("`retailers` debe contener entre 1 y 9 supermercados válidos.")

    body: dict[str, Any] = {
        "items": validated_items,
        "retailers": clean_retailers,
        "include_delivery": bool(include_delivery),
    }
    return _run_and_persist(
        "POST",
        "/api/v1/compare-basket",
        "compare_basket",
        json_body=body,
        label=f"items={len(validated_items)}, include_delivery={bool(include_delivery)}",
    )


# ==============================================================================
# 5. PUNTO DE ENTRADA
# ==============================================================================
if __name__ == "__main__":
    # Ejecuta una única consulta de cesta para generar un snapshot en Bronze.
    compare_basket_bronze()