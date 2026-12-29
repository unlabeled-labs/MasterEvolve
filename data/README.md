# Datos del proyecto — Ahorrando

## Cómo obtener y transformar la muestra
1. Crea un archivo `.env` local (fuera del repositorio) con las variables necesarias, como `SUPERFUDIS_BASE_URL` y, si aplica, `SUPERFUDIS_BEARER_TOKEN`.
2. Instala las dependencias del entorno (`requests` y `pandas`).
3. **Bronze:** ejecuta `src/01_bronze.py` (respetando el límite de 3 req/min y máx. 10 ítems) para guardar los JSON sin modificar.
4. **Silver:** ejecuta `python src/02_silver.py` para aplanar el JSON base en un CSV limpio de ofertas (sin generar CSV de faltantes; las ausencias se derivan al cruzar contra los retailers solicitados o en SQL).
5. **Gold (SQLite):** ejecuta `python src/03_load_silver_sqlite.py` para cargar Silver en `data/gold/ahorrando.sqlite` y materializar las tablas de resumen (base escalable a PostgreSQL/Neon).

## Estructura y rutas en el repositorio
- **Bronze (raw):** `data/bronze/superfudis/`
  - `compare_basket_20261207T142920Z_exp1_inicial.json`
  - `compare_basket_20261207T183703Z_base.json`
- **Silver (limpio):** `data/silver/superfudis/`
  - `superfudis_offers_20261207T183703Z_base.csv` (31 filas, 21 columnas; sin duplicados en `ingested_at_utc`, `query`, `retailer_norm`).
- **Gold (SQLite local):** `data/gold/ahorrando.sqlite` (reconstruible desde Silver con los scripts en `sql/sqlite/`).

## Variables principales (Bronze / Silver)
- **Trazabilidad:** `ingested_at_utc`, `item_order`, `query`, `ref_ean`, `source_url`.
- **Tienda:** `retailer` y `retailer_norm`.
- **Producto y formato:** `offer_name`, `brand`, `ean`, `format`, `volume_total`, `unit_size_value`, `unit_size_unit`.
- **Precio y comparabilidad:** `price_eur`, `eur_per_unit`, `comparison_unit`, `match_type`.
- **Flags de auditoría en Silver:** `is_exact_match`, `has_unit_price`, `same_ean_as_ref` (se conservan nulos de unidad/formato sin imputar).