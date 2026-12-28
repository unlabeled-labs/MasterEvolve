import json
from pathlib import Path
import pandas as pd

# Tipos de coincidencia que consideramos exactas (mismo producto y formato de referencia)
EXACT_TYPES = {"exact_ean", "exact_master"}


def build_silver(bronze_path: Path, silver_dir: Path) -> Path:
    """Transforma un JSON de la capa Bronze en un CSV limpio de ofertas (capa Silver)."""
    # 1. CARGA: leer el JSON original sin modificarlo
    with bronze_path.open(encoding="utf-8") as f:
        payload = json.load(f)

    # Metadatos comunes de la captura y lista de productos consultados
    ingested_at = payload["bronze_metadata"]["ingested_at_utc"]
    items = payload["raw_response"]["items"]

    # 2. TRANSFORMACIÓN: aplanar cada oferta a una fila (producto consultado x supermercado)
    offer_rows = []
    for idx, item in enumerate(items):
        query = item["query"]
        # EAN del producto de referencia que devuelve la API para esa consulta
        ref_ean = (item.get("product") or {}).get("ean")

        for o in item.get("offers", []):
            retailer_raw = (o.get("retailer") or "").strip()
            match_type = o.get("match_type")
            eur_unit = o.get("eur_per_unit")
            ean = o.get("ean")

            offer_rows.append({
                # Trazabilidad de la captura y la consulta
                "ingested_at_utc": ingested_at,
                "item_order": idx,
                "query": query,
                "ref_ean": ref_ean,
                # Supermercado (original limpio y normalizado en minúsculas para cruces en SQL)
                "retailer": retailer_raw,
                "retailer_norm": retailer_raw.lower(),
                # Datos del producto ofertado (colapsando espacios dobles en el nombre)
                "offer_name": " ".join((o.get("name") or "").split()),
                "brand": o.get("brand"),
                "ean": ean,
                "format": o.get("format"),
                "volume_total": o.get("volume_total"),
                "unit_size_value": o.get("unit_size_value"),
                "unit_size_unit": o.get("unit_size_unit"),
                # Precios y unidad de comparación (sin imputar nulos)
                "price_eur": o.get("price_eur"),
                "eur_per_unit": eur_unit,
                "comparison_unit": o.get("comparison_unit"),
                "match_type": match_type,
                # Flags de auditoría para filtrar fácilmente en SQL / capa Gold
                "is_exact_match": match_type in EXACT_TYPES,
                "has_unit_price": eur_unit is not None,
                "same_ean_as_ref": ean is not None and ean == ref_ean,
                "source_url": o.get("source_url"),
            })

    df_offers = pd.DataFrame(offer_rows)

    # 3. VALIDACIÓN: comprobar integridad básica antes de escribir (sin borrar filas)
    if not df_offers.empty:
        # No debe haber dos filas para la misma captura, consulta y supermercado
        dup_keys = df_offers.duplicated(subset=["ingested_at_utc", "query", "retailer_norm"]).sum()
        assert dup_keys == 0, f"Duplicados inesperados en Silver: {dup_keys}"
        # Los precios informados deben ser positivos
        assert (df_offers["price_eur"].isna() | (df_offers["price_eur"] > 0)).all(), "Precios <= 0 detectados"

    # 4. SALIDA: crear carpeta si no existe y guardar CSV con ID de captura
    silver_dir.mkdir(parents=True, exist_ok=True)
    capture_id = bronze_path.stem.removeprefix("compare_basket_")
    offers_out = silver_dir / f"superfudis_offers_{capture_id}.csv"
    df_offers.to_csv(offers_out, index=False, encoding="utf-8")
    return offers_out


if __name__ == "__main__":
    # Localizar la raíz de MasterEvolve de forma relativa 
    base = Path.cwd()
    repo_root = next(
        (p for p in [base, *base.parents] if (p / "data/bronze/superfudis").exists()),
        base / "MasterEvolve" if (base / "MasterEvolve/data/bronze/superfudis").exists() else base,
    )

    # Rutas de entrada (Bronze) y salida (Silver)
    bronze_path = repo_root / "data/bronze/superfudis/compare_basket_20261207T183703Z_base.json"
    silver_dir = repo_root / "data/silver/superfudis"

    offers_csv = build_silver(bronze_path, silver_dir)
    print("Generado:", offers_csv)

    