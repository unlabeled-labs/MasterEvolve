PRAGMA foreign_keys = ON;

-- Carga limpia desde Silver (1 fila por captura, consulta y supermercado)
CREATE TABLE IF NOT EXISTS silver_offers (
    ingested_at_utc     TEXT    NOT NULL,
    item_order          INTEGER NOT NULL,
    query               TEXT    NOT NULL,
    ref_ean             INTEGER,
    retailer            TEXT    NOT NULL,
    retailer_norm       TEXT    NOT NULL,
    offer_name          TEXT    NOT NULL,
    brand               TEXT,
    ean                 INTEGER,
    format              TEXT,
    volume_total        REAL,
    unit_size_value     REAL,
    unit_size_unit      TEXT,
    price_eur           REAL    NOT NULL CHECK (price_eur > 0),
    eur_per_unit        REAL,
    comparison_unit     TEXT,
    match_type          TEXT    NOT NULL,
    is_exact_match      INTEGER NOT NULL CHECK (is_exact_match IN (0, 1)),
    has_unit_price      INTEGER NOT NULL CHECK (has_unit_price IN (0, 1)),
    same_ean_as_ref     INTEGER NOT NULL CHECK (same_ean_as_ref IN (0, 1)),
    source_url          TEXT,
    PRIMARY KEY (ingested_at_utc, query, retailer_norm)
);

-- Dimensiones derivadas (esquema escalable a PostgreSQL)
CREATE TABLE IF NOT EXISTS dim_retailer (
    retailer_norm       TEXT PRIMARY KEY,
    retailer_display    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_query (
    ingested_at_utc     TEXT    NOT NULL,
    query               TEXT    NOT NULL,
    item_order          INTEGER NOT NULL,
    ref_ean             INTEGER,
    PRIMARY KEY (ingested_at_utc, query)
);

-- Tabla Gold materializada: resumen de cobertura y totales por tienda
CREATE TABLE IF NOT EXISTS gold_basket_retailer_summary (
    ingested_at_utc                 TEXT    NOT NULL,
    retailer_norm                   TEXT    NOT NULL,
    retailer_display                TEXT    NOT NULL,
    queries_total                   INTEGER NOT NULL,
    exact_matches_count             INTEGER NOT NULL,
    substitutes_count               INTEGER NOT NULL,
    missing_count                   INTEGER NOT NULL,
    non_comparable_subs_count       INTEGER NOT NULL,
    is_complete_exact_basket        INTEGER NOT NULL CHECK (is_complete_exact_basket IN (0, 1)),
    is_complete_with_subs_basket    INTEGER NOT NULL CHECK (is_complete_with_subs_basket IN (0, 1)),
    total_exact_eur                 REAL,
    total_with_subs_eur             REAL,
    PRIMARY KEY (ingested_at_utc, retailer_norm)
);